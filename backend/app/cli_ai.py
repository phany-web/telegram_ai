"""CLI commands for AI providers and models (until the admin dashboard exists).

python -m app.cli providers import-env       store keys from .env (encrypted) and test them
python -m app.cli providers list
python -m app.cli providers test gemini
python -m app.cli models discover gemini --type text --search flash
python -m app.cli models add gemini <identifier> --category fast --default
python -m app.cli models list
python -m app.cli models update <id> --fallback <id> | --enable | --disable | --default
python -m app.cli models remove <id>
python -m app.cli ai ask "Hello"                   send a real request through the AI Router
"""

from __future__ import annotations

import argparse
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AIProvider
from app.models.enums import MessageRole, ModelCategory, ModelType, ProviderType, RequestType
from app.repositories.ai import AIRepository
from app.services.ai import management
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.ai.types import ChatMessage, ProviderError


def add_parsers(sub: argparse._SubParsersAction) -> None:
    providers = sub.add_parser("providers", help="Manage AI providers").add_subparsers(
        dest="action", required=True
    )
    providers.add_parser("import-env", help="Save provider keys from .env (encrypted) and test them")
    providers.add_parser("list", help="List providers")
    p = providers.add_parser("test", help="Test a provider's API key")
    p.add_argument("provider", help="gemini | openai | openrouter, or the provider name")

    models = sub.add_parser("models", help="Manage AI models").add_subparsers(dest="action", required=True)
    p = models.add_parser("discover", help="List models the provider offers to your key")
    p.add_argument("provider")
    p.add_argument("--type", choices=[t.value for t in ModelType])
    p.add_argument("--search")
    models.add_parser("list", help="List configured models")
    p = models.add_parser("add", help="Add a model (validated against the provider)")
    p.add_argument("provider")
    p.add_argument("identifier")
    p.add_argument("--name", help="Display name shown to users")
    p.add_argument("--type", choices=[t.value for t in ModelType])
    p.add_argument("--category", choices=[c.value for c in ModelCategory], default="general")
    p.add_argument("--default", action="store_true", help="Make it the default model for its type")
    p.add_argument("--disabled", action="store_true", help="Add without enabling")
    p.add_argument("--input-cost", type=Decimal, help="USD per 1M input tokens (for cost estimates)")
    p.add_argument("--output-cost", type=Decimal, help="USD per 1M output tokens")
    p.add_argument("--order", type=int, default=100, help="Sort order in the model menu")
    p = models.add_parser("update", help="Change a model")
    p.add_argument("model_id", type=int)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--enable", action="store_true")
    group.add_argument("--disable", action="store_true")
    p.add_argument("--default", action="store_true")
    p.add_argument("--fallback", help="Fallback model id, or 'none'")
    p.add_argument("--name")
    p.add_argument("--category", choices=[c.value for c in ModelCategory])
    p.add_argument("--input-cost", type=Decimal)
    p.add_argument("--output-cost", type=Decimal)
    p = models.add_parser("remove", help="Delete a model")
    p.add_argument("model_id", type=int)

    ai = sub.add_parser("ai", help="Send a test request").add_subparsers(dest="action", required=True)
    p = ai.add_parser("ask", help="Ask the default text model (or --model) a question")
    p.add_argument("prompt")
    p.add_argument("--model", type=int, help="Model id")


async def run(args: argparse.Namespace) -> int:
    from app.database.session import SessionLocal, engine

    registry = ProviderRegistry()
    try:
        async with SessionLocal() as db:
            code = await _dispatch(args, db, registry)
            await db.commit()
            return code
    except (management.ModelValidationError, LookupError) as exc:
        print(f"Error: {exc}")
        return 1
    except ProviderError as exc:
        print(f"Provider error ({exc.code}): {exc.message}")
        return 1
    finally:
        await registry.close()
        await engine.dispose()


async def _provider(db: AsyncSession, ref: str) -> AIProvider:
    repo = AIRepository(db)
    record = None
    if ref.lower() in {t.value for t in ProviderType}:
        record = await repo.get_provider_by_type(ProviderType(ref.lower()))
    record = record or await repo.get_provider_by_name(ref)
    if record is None:
        raise LookupError(f"No provider '{ref}'. Run: python -m app.cli providers import-env")
    return record


async def _dispatch(args: argparse.Namespace, db: AsyncSession, registry: ProviderRegistry) -> int:
    from app.core.config import get_settings

    repo = AIRepository(db)
    command, action = args.command, args.action

    if (command, action) == ("providers", "import-env"):
        settings = get_settings()
        keys = {
            ProviderType.GEMINI: settings.gemini_api_key,
            ProviderType.OPENAI: settings.openai_api_key,
            ProviderType.OPENROUTER: settings.openrouter_api_key,
        }
        found = False
        for provider_type, secret in keys.items():
            if secret is None or not secret.get_secret_value().strip():
                continue
            found = True
            record = await management.save_provider_key(db, provider_type, secret.get_secret_value())
            error = await management.test_provider(db, record, registry)
            status = "active" if error is None else f"ERROR: {error}"
            print(f"{record.name:<16} key ****{record.api_key_hint}  {status}")
        if not found:
            print("No provider keys in .env (GEMINI_API_KEY, OPENAI_API_KEY, OPENROUTER_API_KEY).")
        return 0

    if (command, action) == ("providers", "list"):
        for p in await repo.list_providers():
            hint = f"****{p.api_key_hint}" if p.api_key_hint else "no key"
            print(f"{p.id:>3}  {p.name:<16} {p.provider_type.value:<11} {p.status.value:<9} {hint}")
            if p.last_error:
                print(f"     last error: {p.last_error}")
        return 0

    if (command, action) == ("providers", "test"):
        record = await _provider(db, args.provider)
        error = await management.test_provider(db, record, registry)
        print(f"{record.name}: " + ("OK (active)" if error is None else f"FAILED: {error}"))
        return 0 if error is None else 1

    if (command, action) == ("models", "discover"):
        record = await _provider(db, args.provider)
        infos = await management.discover_models(record, registry)
        if args.type:
            infos = [m for m in infos if m.suggested_type == ModelType(args.type)]
        if args.search:
            infos = [m for m in infos if args.search.lower() in (m.identifier + m.display_name).lower()]
        for m in sorted(infos, key=lambda m: m.identifier):
            kind = m.suggested_type.value if m.suggested_type else "?"
            ctx = f"{m.context_window:,}" if m.context_window else "-"
            price = ""
            if m.input_cost_per_million is not None:
                price = f"  ${m.input_cost_per_million}/${m.output_cost_per_million} per 1M"
            print(f"{m.identifier:<50} {kind:<13} ctx {ctx:>10}{price}")
        print(f"\n{len(infos)} models. The type column is a suggestion; confirm with --type when adding.")
        return 0

    if (command, action) == ("models", "list"):
        for m in await repo.list_models():
            flags = ("enabled" if m.is_enabled else "disabled") + (", DEFAULT" if m.is_default else "")
            fallback = f" -> fallback {m.fallback_model_id}" if m.fallback_model_id else ""
            print(
                f"{m.id:>3}  {m.display_name:<28} {m.model_type.value:<6} {m.category.value:<9} "
                f"{m.provider.name:<14} {m.model_identifier}  [{flags}]{fallback}"
            )
        return 0

    if (command, action) == ("models", "add"):
        record = await _provider(db, args.provider)
        model = await management.add_model(
            db,
            record,
            registry,
            args.identifier,
            display_name=args.name,
            model_type=ModelType(args.type) if args.type else None,
            category=ModelCategory(args.category),
            enabled=not args.disabled,
            make_default=args.default,
            input_cost_per_million=args.input_cost,
            output_cost_per_million=args.output_cost,
            sort_order=args.order,
        )
        print(f"Added model {model.id}: {model.display_name} ({model.model_type.value})")
        return 0

    if (command, action) in {("models", "update"), ("models", "remove")}:
        model = await repo.get_model(args.model_id)
        if model is None:
            raise LookupError(f"No model with id {args.model_id}")
        if action == "remove":
            await db.delete(model)
            print(f"Removed model {args.model_id}")
            return 0
        if args.enable or args.disable:
            model.is_enabled = bool(args.enable)
        if args.name:
            model.display_name = args.name
        if args.category:
            model.category = ModelCategory(args.category)
        if args.input_cost is not None:
            model.input_cost_per_million = args.input_cost
        if args.output_cost is not None:
            model.output_cost_per_million = args.output_cost
        if args.fallback:
            fallback = None if args.fallback.lower() == "none" else await repo.get_model(int(args.fallback))
            if args.fallback.lower() != "none" and fallback is None:
                raise LookupError(f"No model with id {args.fallback}")
            await management.set_fallback(db, model, fallback)
        if args.default:
            await management.set_default_model(db, model)
        await db.flush()
        print(f"Updated model {model.id}")
        return 0

    if (command, action) == ("ai", "ask"):
        router = AIRouter(db, registry)
        try:
            result = await router.generate_text(
                [ChatMessage(role=MessageRole.USER, content=args.prompt)],
                request_type=RequestType.CHAT,
                model_id=args.model,
            )
        except AIUnavailableError as exc:
            print(f"No model could answer (reason: {exc.reason}).")
            return 1
        except AIContentBlockedError:
            print("The provider's safety filter refused this request.")
            return 1
        print(result.text)
        print(
            f"\n[{result.model.display_name} | in {result.input_tokens} / out {result.output_tokens} tokens"
            f"{' | via fallback' if result.used_fallback else ''}]"
        )
        return 0

    return 1
