#!/usr/bin/env python3
"""Read-only local readiness report. Author: JunyoungJung · 2026-10-22."""

import argparse
import importlib.metadata
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mobile_qa.release import ROOT, read_json, verify_release
from mobile_qa.storage import load_settings, verify_storage, workspace_directory
sys.path.insert(0, str(ROOT / 'skills/test-accounts/scripts'))
from build_ios_input import package_identity
from build_android_input import android_sdk, java_home


def cli_version(binary):
    """Read only the package whose declared bin resolves to this executable."""
    if not binary:
        return None
    try:
        entry = Path(binary).resolve(strict=True)
        for parent in entry.parents:
            manifest = parent / "package.json"
            if not manifest.is_file() or manifest.is_symlink():
                continue
            package = read_json(manifest)
            if not isinstance(package, dict) or package.get("name") != "agent-device":
                continue
            bins = package.get("bin")
            relative = bins.get("agent-device") if isinstance(bins, dict) else bins
            version = package.get("version")
            if (isinstance(relative, str) and (parent / relative).resolve(strict=True) == entry
                    and isinstance(version, str) and re.fullmatch(r"[0-9]+[.][0-9]+[.][0-9]+", version)):
                return version
            return None
    except (OSError, RuntimeError, ValueError):
        return None
    return None


def compatibility(tools):
    pins = dict(line.split("==", 1) for line in (ROOT / "requirements.txt").read_text().splitlines()
                if "==" in line and not line.startswith("#"))
    result = {name: "missing" if not tools.get(name) else "pinned" if tools[name] == pin else "different"
              for name, pin in pins.items()}
    result["python"] = "supported" if (3, 11) <= sys.version_info[:2] <= (3, 13) else "outside_matrix"
    if "agent-device" in tools:
        version = tools.get("agent_device_version")
        result["agent-device"] = ("missing" if not tools["agent-device"] else "unknown" if not version
                                  else "reviewed" if version in ("0.21.30", "0.22.4") else "unreviewed")
    return result


def command_contract(version):
    if version == "0.21.30":
        return dict(open_snapshot="--foreground", native_replay="built_in", maestro_yaml="built_in")
    if version and version.startswith("0.22."):
        return dict(open_snapshot="default", native_replay="@agent-device/replay",
                    maestro_yaml="@agent-device/maestro", plugins_checked=False)
    return dict(open_snapshot="check_help", native_replay="check_help", maestro_yaml="check_help")


def detect_tools(*, simulator=False, emulator=False):
    tools = {'macos': sys.platform == 'darwin', 'python': sys.version.split()[0]}
    for name in ['Pillow', 'numpy', 'markdown-it-py']:
        try:
            tools[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            tools[name] = None
    if emulator:
        tools.update(android=shutil.which("android"), adb=shutil.which("adb"), emulator=shutil.which("emulator"))
        try:
            sdk = android_sdk()
            for name, path in (("adb", sdk / "platform-tools/adb"), ("emulator", sdk / "emulator/emulator")):
                if path.is_file() and os.access(path, os.X_OK):
                    tools[name] = str(path.resolve())
        except (OSError, ValueError):
            pass
        return tools
    if simulator:
        tools.update(xcrun=None, simctl=None)
        if tools['macos']:
            try:
                xcrun = Path('/usr/bin/xcrun')
                if not xcrun.is_file() or not os.access(xcrun, os.X_OK):
                    return tools
                tools['xcrun'] = str(xcrun)
                result = subprocess.run([str(xcrun), '--find', 'simctl'], capture_output=True, text=True, check=False, timeout=10)
                path = Path(result.stdout.strip())
                if result.returncode == 0 and path.is_absolute() and path.is_file() and os.access(path, os.X_OK):
                    tools['simctl'] = str(path)
            except (OSError, ValueError, subprocess.SubprocessError):
                pass
        return tools
    for name in ['agent-device', 'swiftc', 'codesign', 'xcodebuild', 'adb', 'java']:
        tools[name] = shutil.which(name)
    tools['agent_device_version'] = cli_version(tools['agent-device'])
    tools['screen_record_command'] = False
    if tools['macos']:
        try:
            result = subprocess.run(
                ['/usr/bin/xcrun', 'devicectl', 'device', 'capture', 'screen-record', '--help'],
                capture_output=True, text=True, check=False, timeout=10)
            tools['screen_record_command'] = result.returncode == 0 and all(
                option in result.stdout for option in ('screen-record', '--device', '--destination', '--duration'))
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    try:
        source = package_identity()
        tools['agent_device_source'] = {'verified': True, 'package': source['path'], 'version': source['version']}
    except (OSError, ValueError) as error:
        tools['agent_device_source'] = {'verified': False, 'reason': str(error)}
    try:
        jdk = java_home()
        tools.update(jdk_home=str(jdk), java=str(jdk / 'bin/java'), javac=str(jdk / 'bin/javac'))
    except (OSError, ValueError) as error:
        tools.update(jdk_home=None, java=None, javac=None, jdk_error=str(error))
    try:
        adb = android_sdk() / 'platform-tools/adb'
        if adb.is_file() and os.access(adb, os.X_OK):
            tools['adb'] = str(adb.resolve())
    except (OSError, ValueError):
        pass
    return tools


def helper_readiness():
    sys.path.insert(0, str(ROOT / 'skills/test-accounts/scripts'))
    try:
        from keychain_store import verified_helper
        return {'verified': True, 'executable': str(verified_helper())}
    except (OSError, ValueError, RuntimeError) as error:
        return {'verified': False, 'reason': str(error)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--release-only', action='store_true', help='Only verify packaged files; no local settings or dependency checks.')
    mode.add_argument('--simulator', action='store_true', help='Check Simulator capture and pixel comparison without requiring agent-device; UI control, login, and app execution are checked separately.')
    mode.add_argument('--emulator', action='store_true', help='Check Android Emulator tools without connecting to ADB.')
    parser.add_argument('--project-dir', type=Path, help='Report the selected project workspace without creating it.')
    args = parser.parse_args(argv)
    try:
        inventory = verify_release()
        result = {'release': 'verified', 'version': inventory['version']}
        if args.release_only:
            print(json.dumps(result))
            return 0
        if args.simulator:
            tools = detect_tools(simulator=True)
        elif args.emulator:
            tools = detect_tools(emulator=True)
        else:
            tools = detect_tools()
            result['command_contract'] = command_contract(tools.get('agent_device_version'))
            result['not_checked'] = ['device_connection', 'app_execution', 'authentication',
                                     'plugin_loading', 'recording_output']
        result['compatibility'] = compatibility(tools)
        result['warnings'] = [key for key, state in result['compatibility'].items()
                              if state in ('different', 'outside_matrix', 'unreviewed', 'unknown', 'missing')]
        result['tools'] = tools
        result['report_check_available'] = bool(tools.get('Pillow') and tools.get('markdown-it-py'))
        result['features'] = {'pixel_comparison': bool(tools.get('Pillow') and tools.get('numpy'))}
        if args.emulator:
            result.update(target='emulator', scope='adb_and_pixel_comparison',
                          not_checked=['emulator_boot', 'ui_control', 'authentication', 'app_execution'])
            result['features'].update(adb_available=bool(tools.get('adb')),
                                      android_cli_available=bool(tools.get('android')),
                                      emulator_launcher=bool(tools.get('emulator')))
        elif args.simulator:
            result.update(target='simulator', scope='simulator_capture_and_pixel_comparison',
                          not_checked=['ui_control', 'authentication', 'app_execution'])
            result['features']['simulator_capture'] = bool(tools.get('macos') and tools.get('simctl'))
        else:
            result['features'].update(
                ios_screen_record_command=bool(tools.get('screen_record_command')),
                device_qa=bool(tools.get('macos') and tools.get('agent-device')),
                secure_input_version_compatible=tools.get('agent_device_source', {}).get('version') == '0.21.30' and tools.get('agent_device_source', {}).get('verified') is True,
            )
        try:
            settings = verify_storage(load_settings())
            result['storage'] = {'status': 'verified', 'directory': settings['storage_dir']}
            if args.project_dir:
                result['project_workspace'] = str(workspace_directory(args.project_dir, create=False))
            if not (args.simulator or args.emulator):
                result['account_helper'] = helper_readiness()
        except (OSError, ValueError) as error:
            result['storage'] = {'status': 'needs_setup', 'reason': str(error)}
            result['status'] = 'needs_setup'
            print(json.dumps(result, ensure_ascii=False))
            return 1
        required = 'adb_available' if args.emulator else 'simulator_capture' if args.simulator else 'device_qa'
        ready = result['features']['pixel_comparison'] and result['features'][required]
        result['status'] = 'ready' if ready else 'needs_dependencies'
        print(json.dumps(result, ensure_ascii=False))
        return 0 if ready else 1
    except (OSError, ValueError) as error:
        print(json.dumps({'status': 'error', 'message': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
