"""Command line interface for RebillGraph. Command name: rebill."""

import json
import os
import sys
from pathlib import Path

from . import __version__
from .adapters import discover_transcripts
from .schemas import get_schema
from .core import _validated_regular_file, check_budget, compare_transcripts, doctor_transcript, profile_transcript, redact_text, render_annotations, render_check_markdown, render_compare_human, render_doctor_human, render_flame, render_html, render_human, render_markdown, render_sarif, segment_hash
from .pricing import inspect_pricing_pack
from .sessions import profile_sessions, render_sessions_human, render_sessions_markdown

HELP = """RebillGraph alpha: local profiler for coding agent context rebilling.

Usage:
  rebill profile <transcript.jsonl>
  rebill profile <transcript.jsonl> json
  rebill profile <transcript.jsonl> flame
  rebill profile <transcript.jsonl> markdown
  rebill profile <transcript.jsonl> html
  rebill export <transcript.jsonl> <report.html>
  rebill profile <transcript.jsonl> json price-config.json
  rebill profile <transcript.jsonl> json pricing-pack=pack.json pricing-model=MODEL
  rebill profile <transcript.jsonl> json pricing-pack=pack.json pricing-model=MODEL price-override=override.json
  rebill pricing-pack <pack.json> [format=json] [as-of=YYYY-MM-DD]
  rebill check <transcript.jsonl> max-rebilled-share=0.30 max-total-tokens=100000 format=json
  rebill check <transcript.jsonl> max-rebilled-share=0.30 format=sarif
  rebill check <transcript.jsonl> max-rebilled-share=0.30 format=annotations
  rebill check <transcript.jsonl> max-rebilled-share=0.30 format=markdown
  rebill compare <before.jsonl> <after.jsonl>
  rebill compare <before.jsonl> <after.jsonl> json
  rebill sessions <session1.jsonl> <session2.jsonl> [more sessions...]
  rebill sessions <session1.jsonl> <session2.jsonl> format=json
  rebill sessions <session1.jsonl> <session2.jsonl> format=markdown
  rebill multi-session <session1.jsonl> <session2.jsonl> (alias for sessions)
  rebill profile <transcript.jsonl> human harness=claude-code
  rebill profile <transcript.jsonl> human suppress=suppression.json
  rebill suppress-hash < segment.txt
  rebill profile <transcript.jsonl> human tokens=1200 token-source=provider-usage
  rebill profile <transcript.jsonl> human tokenizer-command="python3 my_tokenizer.py"
  rebill schema profile
  rebill schema compare
  rebill schema sessions
  rebill schema pricing-pack
  rebill doctor <transcript.jsonl>
  rebill doctor <transcript.jsonl> json
  rebill redact <file.txt>
  rebill discover <directory> [json]
  rebill version
  rebill help

Input: JSONL, messages array JSON, Cursor style JSON, or plain text fallback.
Price config JSON requires price_per_million_tokens, currency, source and date.
A pricing pack is a dated JSON file with one rate per model. Every rate
requires price, currency, source and date. Rates older than 90 days by
default carry a stale warning and are not presented as current prices.
Use pricing-as-of=YYYY-MM-DD and pricing-stale-after-days=N to change
the staleness check. A price override must carry its own source and date.
Local only. No network. No telemetry.
"""


def main(argv=None):
    try:
        return _main(argv)
    except BrokenPipeError:
        # A downstream reader closed the pipe, for example head. Exit
        # quietly instead of printing a traceback.
        try:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
        except OSError:
            pass
        return 1




def _input_file(raw, label="Transcript"):
    """Return (resolved_path, error) for a user named input file.

    Paths are canonicalised and must name a regular file. A transcript
    outside the working directory is legitimate for a local tool, but a
    directory, device or FIFO is refused before anything is opened.
    """
    try:
        return _validated_regular_file(raw), None
    except FileNotFoundError:
        return None, label + " not found: " + str(raw) + "\n"
    except IsADirectoryError:
        return None, label + " is a directory: " + str(raw) + "\n"
    except (OSError, ValueError) as exc:
        return None, str(exc) + "\n"


def _is_file_quiet(raw):
    try:
        return Path(raw).is_file()
    except (OSError, ValueError):
        return False


def _export_output_file(raw, source):
    """Validate the HTML report destination and return its resolved path.

    Export is the only command that writes a file, so it gets the
    strictest checks: an .html name, no symlink, no directory or special
    file, and never the transcript itself. That stops a crafted output
    argument from overwriting a config file, a script or the source
    transcript with report HTML.
    """
    if "\x00" in raw:
        raise ValueError("path must not contain a null byte")
    output = Path(raw)
    if output.suffix.lower() not in (".html", ".htm"):
        raise ValueError("Export output must be an .html file: " + raw)
    if output.is_symlink():
        raise ValueError("Refusing to write through a symlink: " + raw)
    resolved = output.resolve()
    if resolved == source:
        raise ValueError("Output must not overwrite the transcript.")
    if resolved.exists() and not resolved.is_file():
        raise ValueError("Export output is not a regular file: " + raw)
    return resolved


def _load_suppression_config(value):
    """Return (config, error_message) for a suppression config path."""
    try:
        return json.loads(_validated_regular_file(value).read_text(encoding="utf-8-sig")), None
    except Exception as exc:
        return None, "Invalid suppression config: " + str(exc) + "\n"


def _load_json_config(value, label):
    """Return (config, error_message) for a user named JSON file."""
    try:
        return json.loads(
            _validated_regular_file(value).read_text(
                encoding="utf-8-sig")), None
    except Exception as exc:
        return None, "Invalid " + label + ": " + str(exc) + "\n"


def _render_pricing_pack_human(summary):
    """Render a dated pricing pack inspection for the terminal."""
    def safe(value):
        return str(value or "").replace("\n", " ").replace("\r", " ")
    lines = [
        "RebillGraph dated pricing pack: " + safe(summary["name"]),
        "Checked as of %s. Stale threshold %d days."
        % (summary["as_of"], summary["stale_after_days"]),
    ]
    if summary.get("description"):
        lines.append(safe(summary["description"]))
    for rate in summary["rates"]:
        lines.append(
            "  %s: %s per million tokens, %s, source %s, date %s%s"
            % (safe(rate["model"]), rate["price_per_million_tokens"],
               rate["currency"], safe(rate["source"]), rate["date"],
               " (stale)" if rate["stale"] else ""))
        for key in ("cache_read_price_per_million_tokens",
                    "cache_write_price_per_million_tokens",
                    "output_price_per_million_tokens"):
            if key in rate:
                lines.append("    %s: %s" % (key, rate[key]))
        for warning in rate["warnings"]:
            lines.append("    Pricing warning: " + safe(warning))
    lines.append(summary["label"])
    return "\n".join(lines) + "\n"


def _pricing_pack_command(args):
    if len(args) < 2:
        sys.stderr.write(
            "Usage: rebill pricing-pack <pack.json> "
            "[format=json] [as-of=YYYY-MM-DD] "
            "[stale-after-days=N]\n")
        return 2
    path, error = _input_file(args[1], label="Pricing pack")
    if error:
        sys.stderr.write(error)
        return 2
    output_format = "human"
    inspect_options = {}
    for item in args[2:]:
        if "=" not in item:
            sys.stderr.write(
                "Pricing pack option must use name=value: " + item + "\n")
            return 2
        key, value = item.split("=", 1)
        if key == "format":
            if value.lower() not in ("human", "json"):
                sys.stderr.write("Unknown pricing pack format: " + value + "\n")
                return 2
            output_format = value.lower()
        elif key == "as-of":
            inspect_options["as_of"] = value
        elif key == "stale-after-days":
            try:
                inspect_options["stale_after_days"] = int(value)
            except ValueError:
                sys.stderr.write(
                    "Invalid pricing pack option value: " + item + "\n")
                return 2
        else:
            sys.stderr.write("Unknown pricing pack option: " + key + "\n")
            return 2
    pack, error = _load_json_config(path, "pricing pack")
    if error:
        sys.stderr.write(error)
        return 2
    try:
        summary = inspect_pricing_pack(pack, **inspect_options)
    except ValueError as exc:
        sys.stderr.write("Invalid pricing pack: " + str(exc) + "\n")
        return 2
    if output_format == "json":
        sys.stdout.write(json.dumps(summary, indent=2) + "\n")
    else:
        sys.stdout.write(_render_pricing_pack_human(summary))
    return 0


def _parse_sessions_args(args):
    """Return (paths, output_format, profile_options) or (None, None, code)."""
    paths = []
    output_format = "human"
    profile_options = {}
    for item in args[1:]:
        key = item.split("=", 1)[0] if "=" in item else ""
        if key not in ("format", "harness", "suppress", "limit"):
            paths.append(item)
            continue
        value = item.split("=", 1)[1]
        if key == "format":
            if value.lower() not in ("human", "json", "markdown"):
                sys.stderr.write("Unknown sessions format: " + value + "\n")
                return None, None, 2
            output_format = value.lower()
        elif key == "harness":
            profile_options["harness"] = value
        elif key == "limit":
            try:
                profile_options["top_cross_limit"] = int(value)
            except ValueError:
                sys.stderr.write("Invalid sessions limit: " + item + "\n")
                return None, None, 2
        else:
            config, error = _load_suppression_config(value)
            if error:
                sys.stderr.write(error)
                return None, None, 2
            profile_options["suppression_config"] = config
    return paths, output_format, profile_options


def _sessions_command(args):
    paths, output_format, profile_options = _parse_sessions_args(args)
    if paths is None:
        return profile_options
    if len(paths) < 2:
        sys.stderr.write("Usage: rebill sessions <session1> <session2> [more sessions...] [format=json|markdown]\n")
        return 2
    resolved_paths = []
    for candidate in paths:
        resolved, error = _input_file(candidate)
        if error:
            sys.stderr.write(error)
            return 2
        resolved_paths.append(resolved)
    paths = resolved_paths
    try:
        report = profile_sessions(paths, profile_options)
    except (OSError, ValueError) as exc:
        sys.stderr.write("Sessions failed: " + str(exc) + "\n")
        return 2
    if output_format == "json":
        sys.stdout.write(json.dumps(report, indent=2) + "\n")
    elif output_format == "markdown":
        sys.stdout.write(render_sessions_markdown(report))
    else:
        sys.stdout.write(render_sessions_human(report))
    return 0

def _main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("help", "-h", "--help", "h"):
        sys.stdout.write(HELP)
        return 0
    command = args[0]
    if command in ("version", "--version", "-V"):
        if len(args) > 1:
            sys.stderr.write("version takes no arguments.\n");return 2
        sys.stdout.write("RebillGraph " + __version__ + " alpha\n")
        return 0
    if command == "profile":
        if len(args) < 2:
            sys.stderr.write("Missing transcript path. Run: rebill help\n")
            return 2
        path, error = _input_file(args[1])
        if error:
            sys.stderr.write(error)
            return 2
        output_format=args[2].lower() if len(args)>=3 else "human"
        if output_format not in ("human","json","flame","html","markdown"):
            sys.stderr.write("Unknown profile format: "+output_format+"\n");return 2
        options={}
        user_counts={}
        for extra in args[3:]:
            if "=" in extra and not _is_file_quiet(extra):
                key,value=extra.split("=",1)
                try:
                    if key=="tokens": user_counts["total_tokens"]=int(value)
                    elif key=="rebilled-tokens": user_counts["rebilled_tokens"]=int(value)
                    elif key=="input-tokens": user_counts["input_tokens"]=int(value)
                    elif key=="output-tokens": user_counts["output_tokens"]=int(value)
                    elif key=="token-source": user_counts["source"]=value
                    elif key=="tokenizer": user_counts["tokenizer"]=value
                    elif key=="harness": options["harness"]=value
                    elif key=="tokenizer-command": options["tokenizer_command"]=value
                    elif key=="suppress":
                        config, error = _load_suppression_config(value)
                        if error:
                            sys.stderr.write(error);return 2
                        options["suppression_config"] = config
                    elif key=="pricing-pack":
                        config, error = _load_json_config(value, "pricing pack")
                        if error:
                            sys.stderr.write(error);return 2
                        options["pricing_pack"] = config
                    elif key=="pricing-model": options["pricing_model"]=value
                    elif key=="price-override":
                        config, error = _load_json_config(value, "price override")
                        if error:
                            sys.stderr.write(error);return 2
                        options["price_override"] = config
                    elif key=="pricing-as-of": options["pricing_as_of"]=value
                    elif key=="pricing-stale-after-days":
                        options["pricing_stale_after_days"]=int(value)
                    else:
                        sys.stderr.write("Unknown profile option: "+key+"\n");return 2
                except ValueError:
                    sys.stderr.write("Invalid profile option value: "+extra+"\n");return 2
            else:
                if "price_config" in options:
                    sys.stderr.write("Give one price config file only.\n");return 2
                config, error = _load_json_config(extra, "price config")
                if error:
                    sys.stderr.write(error);return 2
                options["price_config"] = config
        if user_counts: options["user_token_counts"]=user_counts
        try: report = profile_transcript(path,options)
        except (OSError,ValueError) as exc:
            sys.stderr.write(str(exc)+"\n");return 2
        if output_format == "json":
            sys.stdout.write(json.dumps(report, indent=2) + "\n")
        elif output_format == "flame":
            sys.stdout.write(render_flame(report))
        elif output_format == "markdown":
            sys.stdout.write(render_markdown(report))
        elif output_format == "html":
            sys.stdout.write(render_html(report))
        else:
            sys.stdout.write(render_human(report))
        return 0
    if command == "pricing-pack":
        return _pricing_pack_command(args)
    if command == "schema":
        if len(args) != 2:
            sys.stderr.write("Usage: rebill schema profile, compare, doctor, sessions or pricing-pack\n");return 2
        try:
            schema = get_schema(args[1].lower())
        except ValueError as exc:
            sys.stderr.write(str(exc)+"\n");return 2
        sys.stdout.write(json.dumps(schema, indent=2) + "\n")
        return 0
    if command == "doctor":
        if len(args) < 2 or len(args) > 3:
            sys.stderr.write("Usage: rebill doctor <transcript> [json]\n");return 2
        path, error = _input_file(args[1])
        if error:
            sys.stderr.write(error)
            return 2
        output_format = args[2].lower() if len(args) >= 3 else "human"
        if output_format not in ("human", "json"):
            sys.stderr.write("Unknown doctor format: " + output_format + "\n");return 2
        try:
            result = doctor_transcript(path)
        except (OSError, ValueError) as exc:
            sys.stderr.write("Doctor failed: " + str(exc) + "\n");return 2
        if output_format == "json":
            sys.stdout.write(json.dumps(result, indent=2) + "\n")
        else:
            sys.stdout.write(render_doctor_human(result))
        return 0 if result["verdict"] != "not_ready" else 1
    if command == "export":
        if len(args) != 3:
            sys.stderr.write("Usage: rebill export <transcript> <report.html>\n");return 2
        source, error = _input_file(args[1])
        if error:
            sys.stderr.write(error);return 2
        try:
            output = _export_output_file(args[2], source)
            output.parent.mkdir(parents=True,exist_ok=True)
            output.write_text(render_html(profile_transcript(source)),encoding="utf-8")
        except (OSError,ValueError) as exc:
            sys.stderr.write("Export failed: "+str(exc)+"\n");return 2
        sys.stdout.write("Wrote HTML report: "+str(output)+"\n")
        return 0
    if command == "compare":
        if len(args) < 3:
            sys.stderr.write("Usage: rebill compare <before> <after> [json]\n");return 2
        before, error = _input_file(args[1])
        if error:
            sys.stderr.write(error);return 2
        after, error = _input_file(args[2])
        if error:
            sys.stderr.write(error);return 2
        output_format="human"; profile_options={}
        for extra in args[3:]:
            if extra.lower() in ("human","json"): output_format=extra.lower()
            elif extra.startswith("harness="): profile_options["harness"]=extra.split("=",1)[1]
            elif extra.startswith("suppress="):
                config, error = _load_suppression_config(extra.split("=",1)[1])
                if error:
                    sys.stderr.write(error);return 2
                profile_options["suppression_config"] = config
            else:
                sys.stderr.write("Unknown compare option: "+extra+"\n");return 2
        try: comparison=compare_transcripts(before,after,{"before_options":profile_options,"after_options":profile_options})
        except (OSError,ValueError) as exc:
            sys.stderr.write("Compare failed: "+str(exc)+"\n");return 2
        if output_format=="json":
            sys.stdout.write(json.dumps(comparison,indent=2)+"\n")
        else:
            sys.stdout.write(render_compare_human(comparison))
        return 0
    if command in ("sessions", "multi-session"):
        return _sessions_command(args)
    if command == "check":
        if len(args)<2:
            sys.stderr.write("Missing transcript path. Run: rebill help\n");return 2
        path, error = _input_file(args[1])
        if error:
            sys.stderr.write(error);return 2
        limits={};output_format="json"
        for item in args[2:]:
            if "=" not in item:
                sys.stderr.write("Budget option must use name=value: "+item+"\n");return 2
            key,value=item.split("=",1)
            try:
                if key=="max-rebilled-share": limits["max_rebilled_share"]=float(value)
                elif key=="max-total-tokens": limits["max_total_tokens"]=int(value)
                elif key=="format":
                    if value.lower() not in ("json","sarif","annotations","markdown"):
                        sys.stderr.write("Unknown check format: "+value+"\n");return 2
                    output_format=value.lower()
                else: sys.stderr.write("Unknown budget option: "+key+"\n");return 2
            except ValueError:
                sys.stderr.write("Invalid budget value: "+item+"\n");return 2
        if "max_rebilled_share" in limits and not 0 <= limits["max_rebilled_share"] <= 1:
            sys.stderr.write("max-rebilled-share must be between 0 and 1.\n");return 2
        if "max_total_tokens" in limits and limits["max_total_tokens"] < 0:
            sys.stderr.write("max-total-tokens must not be negative.\n");return 2
        try: report=profile_transcript(path)
        except (OSError,ValueError) as exc:
            sys.stderr.write(str(exc)+"\n");return 2
        result=check_budget(report,**limits)
        if output_format=="sarif":
            sys.stdout.write(json.dumps(render_sarif(report,result),indent=2)+"\n")
        elif output_format=="annotations":
            sys.stdout.write(render_annotations(report,result))
        elif output_format=="markdown":
            sys.stdout.write(render_check_markdown(report,result))
        else:
            sys.stdout.write(json.dumps(result,indent=2)+"\n")
        return 0 if result["passed"] else 1
    if command == "suppress-hash":
        if len(args) > 1:
            sys.stderr.write("suppress-hash takes no arguments. Pipe one segment on stdin.\n");return 2
        text = sys.stdin.read().strip()
        if not text:
            sys.stderr.write("Pipe one segment on stdin. Only its hash is printed.\n");return 2
        sys.stdout.write(json.dumps({"suppressed_hashes": [segment_hash(text)],
                                     "suppressed_recommendations": []}, indent=2) + "\n")
        return 0
    if command == "redact":
        if len(args) != 2:
            sys.stderr.write("Missing file path. Run: rebill help\n")
            return 2
        path, error = _input_file(args[1], label="File")
        if error:
            sys.stderr.write(error)
            return 2
        try: text=path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError as exc:
            sys.stderr.write("Could not read file: "+str(exc)+"\n");return 2
        sys.stdout.write(redact_text(text))
        return 0
    if command == "discover":
        if len(args) < 2 or len(args) > 3:
            sys.stderr.write("Usage: rebill discover <directory> [json]\n");return 2
        output_format = args[2].lower() if len(args) >= 3 else "human"
        if output_format not in ("human", "json"):
            sys.stderr.write("Unknown discover format: " + output_format + "\n");return 2
        try:
            result = discover_transcripts(args[1])
        except ValueError as exc:
            sys.stderr.write(str(exc) + "\n");return 2
        if output_format == "json":
            sys.stdout.write(json.dumps(result, indent=2) + "\n")
        else:
            sys.stdout.write("Transcript candidates in %s (metadata only, content not read):\n" % result["directory"])
            for item in result["candidates"]:
                sys.stdout.write("  %s  %d bytes\n" % (item["path"], item["bytes"]))
            if result["truncated"]:
                sys.stdout.write("  Truncated at limit.\n")
        return 0
    sys.stderr.write("Unknown command: " + command + "\nRun: rebill help\n")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
