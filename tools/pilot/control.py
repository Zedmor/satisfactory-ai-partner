"""Control the local Satisfactory Pioneer and execute planner missions through CLI or MCP."""

import argparse
import inspect
import json
import sys

from actions import bridge, commands, server
from missions import Mission


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("mcp", help="Serve MCP over stdio")
    subs.add_parser(
        "install",
        help="Install or refresh the control extension in the existing game bridge",
    )
    for name, fn in commands.items():
        sub = subs.add_parser(
            name.replace("_", "-"), help=fn.__doc__, description=fn.__doc__
        )
        for arg, param in inspect.signature(fn).parameters.items():
            opt = "--" + arg.replace("_", "-")
            if param.annotation is bool:
                sub.add_argument(
                    opt, action=argparse.BooleanOptionalAction, default=param.default
                )
            else:
                conv = (
                    Mission.model_validate_json
                    if param.annotation is Mission
                    else param.annotation
                )
                sub.add_argument(
                    opt,
                    type=conv,
                    required=param.default is param.empty,
                    default=None if param.default is param.empty else param.default,
                )
    values = vars(parser.parse_args())
    command = values.pop("command")
    if command == "mcp":
        server.run(transport="stdio")
    elif command == "install":
        from install_sensor import install

        install(bridge().mailbox.parent / "Scripts")
        print("Installed SatisfactoryAgent control extension")
    else:
        result = commands[command.replace("-", "_")](**values)
        print(json.dumps(result, ensure_ascii=False, allow_nan=False))
        if result.get("outcome") not in (None, "completed") or result.get("state") in {
            "error",
            "blocked",
            "interrupted",
            "stalled",
            "no_climb",
            "no_new_actor",
            "no_inventory_change",
        }:
            return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        sys.exit(2)
