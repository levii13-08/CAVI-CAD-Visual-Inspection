"""Phase 1 validation command; no component detection is performed."""
import argparse
import json
import logging
import time

from .config import ProjectConfig
from .data_loader import discover_cases, validate_case
from .logging_config import configure_logging
from .schemas import InputError


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["validate", "inventory", "register", "register31", "inspect"])
    parser.add_argument("--min-component-area", type=int, default=64)
    parser.add_argument("--min-core-area", type=int, default=9)
    parser.add_argument("--mode", choices=["classical","cad","sibling","hybrid"], default="classical")
    parser.add_argument("--device", choices=["cpu","cuda"], default="cpu")
    parser.add_argument("--root", help="Project root; defaults to the source checkout")
    parser.add_argument("--log-level", choices=["DEBUG", "INFO", "WARNING", "ERROR"], default="INFO")
    args = parser.parse_args(argv)
    start = time.perf_counter()
    try:
        config = ProjectConfig.from_root(args.root)
        log_path = configure_logging(config.logs, args.log_level)
        logging.getLogger("cavi").info("Validating inputs under %s", config.dataset)
        if args.command == "inspect":
            from .pipeline import inspect_case
            results = [inspect_case(case, config.root, mode=args.mode, device=args.device)
                       for case in discover_cases(config)]
        elif args.command in {"register", "register31"}:
            from .registration_diagnostics import export_registration
            extractor=None
            if args.command=='register31':
                from .features import DinoFeatures
                extractor=DinoFeatures(config.root)
            results = [export_registration(case, config.root, extractor=extractor) for case in discover_cases(config)]
        elif args.command == "inventory":
            from .inventory import export_inventory
            from .mask_parser import MaskPolicy
            policy = MaskPolicy(args.min_component_area, args.min_core_area)
            results = [export_inventory(case, config.root / "outputs" / "diagnostics", policy)
                       for case in discover_cases(config)]
        else:
            results = [validate_case(case) for case in discover_cases(config)]
        elapsed = time.perf_counter() - start
        logging.getLogger("cavi").info("Validated %d cases in %.3fs; log=%s", len(results), elapsed, log_path)
        print(json.dumps({"status": {"inspect":"INSPECTION_EXPORTED", "validate":"VALID_INPUTS", "inventory":"INVENTORY_EXPORTED", "register":"REGISTRATION_EVALUATED", "register31":"REGISTRATION_EVALUATED"}[args.command], "elapsed_seconds": elapsed,
                          "log_path": str(log_path), "cases": results}, indent=2))
        return 0
    except (InputError, OSError) as exc:
        logging.getLogger("cavi").error("Validation failed: %s", exc)
        return 2
