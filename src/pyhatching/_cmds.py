"""Commands for the main func to dispatch."""

import pathlib
import re

from pydantic import ValidationError

from . import PyHatchingClient
from .base import ErrorResponse, SubmissionRequest


def check_and_print_err(obj):
    """Check if obj is an ErrorResponse and print it before returning True, else False."""
    if isinstance(obj, ErrorResponse):
        print(f"{obj.error}: {obj.message}")
        return True
    return False


def check_and_print_sample_err(obj, sample: str) -> bool:
    """Like check_and_print_err, but name the sample. None means it wasn't found."""
    if obj is None:
        print(f"No sample found for {sample}")
        return True
    if isinstance(obj, ErrorResponse):
        print(f"{obj.error} for {sample}: {obj.message}")
        return True
    return False


def sample_path(path: pathlib.Path, sample: str, suffix: str = "") -> pathlib.Path:
    """Return the file to save to, which is named after the sample if path is a dir."""
    if path.is_dir():
        # An ssdeep hash contains ":" and may contain "/".
        return path / (re.sub(r"[/:]", "_", sample) + suffix)
    return path


async def do_profile(client: PyHatchingClient, args):
    """Handle the profile command."""

    if args.action == "list":
        profiles = await client.get_profiles()
        if check_and_print_err(profiles):
            return
        print(profiles)
    elif args.action == "get" and args.profile is None:
        print("Must specify a profile to get!")
        return
    elif args.action == "get":
        profile = await client.get_profile(args.profile)
        if check_and_print_err(profile):
            return
        print(profile)
    elif args.action == "create":
        profile = await client.submit_profile(
            args.name,
            args.tags,
            args.timeout,
            args.network,
        )
        if check_and_print_err(profile):
            return
        print(profile)


async def do_samples(client: PyHatchingClient, args):
    """Handle the samples command."""

    if args.action in ("download", "report"):
        if len(args.sample) > 1 and not args.path.is_dir():
            print(f"The path must be an existing dir for multiple samples: {args.path}")
            return

    if args.action == "download":
        for sample in args.sample:
            sample_bytes = await client.download_sample(sample)
            if sample_bytes:
                with open(sample_path(args.path, sample), "wb") as fd:
                    fd.write(sample_bytes)
            else:
                print(f"No bytes found for {sample}")

    elif args.action == "info":
        for sample in args.sample:
            sample_info = await client.get_sample(sample)
            if not check_and_print_sample_err(sample_info, sample):
                print(sample_info)

    elif args.action == "report":
        for sample in args.sample:
            report = await client.overview(sample)
            if not check_and_print_sample_err(report, sample):
                with open(sample_path(args.path, sample, ".json"), "w") as fd:
                    fd.write(report.json(indent=2))

    elif args.action == "submit":
        profile_args = {"profile": args.profile, "pick": args.pick}
        profile = {k: v for k, v in profile_args.items() if v is not None}

        defaults_args = {"network": args.network, "timeout": args.timeout}
        defaults = {k: v for k, v in defaults_args.items() if v is not None}

        try:
            submit_args = SubmissionRequest(
                kind=args.kind,
                url=args.url,
                target=args.target,
                interactive=args.interactive,
                password=args.password,
                profiles=[profile] if profile else None,
                user_tags=args.tags,
                defaults=defaults if defaults else None,
            )
        except ValidationError as err:
            print(f"Unable to validate sample submission args: {err}")
            return
        sample = await client.submit_sample(submit_args, args.file)
        if check_and_print_err(sample):
            return
        print(sample)


async def do_search(client: PyHatchingClient, args):
    """Handle the search command."""

    samples = await client.search(args.query)
    if check_and_print_err(samples):
        return
    print(samples)


async def do_yara(client: PyHatchingClient, args):
    """Handle the yara command."""

    if args.action == "get":
        rule = await client.get_rule(args.name)
        if check_and_print_err(rule):
            return
        fpath = args.path if args.path else args.name
        with open(fpath, "w") as fd:
            fd.write(rule.rule)
            print(f"Wrote {rule.name} to {fpath}")
        if rule.warnings:
            print(f"Rule warnings!\n\n{rule.warnings}\n")
    if args.action in ("create", "update"):
        with open(args.path, "r") as fd:
            rule_str = fd.read()
        # TODO Print the response here
        if args.action == "create":
            ret = await client.submit_rule(args.name, rule_str)
        else:
            ret = await client.update_rule(args.name, rule_str)
        if check_and_print_err(ret):
            return
        if ret is None:
            print(f"Successfully {args.action}d {args.name}!")
        else:
            print(ret)
    if args.action == "export":
        rules = await client.get_rules()
        if check_and_print_err(rules):
            return
        for rule in rules.rules:
            with open(args.path / rule.name, "w") as fd:
                fd.write(rule.rule)
