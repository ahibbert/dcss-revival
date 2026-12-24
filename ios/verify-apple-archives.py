"""Fail before linking on unexpected Apple platforms or too-new deployment targets."""
import argparse
import collections
from pathlib import Path
import re
import subprocess

def xcrun(*args):
    return subprocess.check_output(['xcrun', *args], text=True)

def audit(path, target, minimum):
    architectures = xcrun('lipo', '-archs', path).split()
    if architectures != ['arm64']:
        raise ValueError(f'{path}: expected thin arm64, found {architectures}')
    members = [name for name in xcrun('ar', '-t', path).splitlines()
               if not name.startswith('__.SYMDEF')]
    raw = xcrun('otool', '-l', path)
    entries = re.findall(r'\bcmd LC_BUILD_VERSION\s+cmdsize \d+\s+platform (\S+)\s+minos ([0-9.]+)',raw)
    if not members or len(entries) != len(members):
        raise ValueError(f'{path}: {len(entries)} platform records for {len(members)} members')
    sections = re.split(r'^' + re.escape(str(path)) + r'\((.+)\):\s*$', raw, flags=re.M)
    if sections[1::2] != members:
        raise ValueError(f'{path}: archive member names or order disagree')
    for name, body in zip(members, sections[2::2]):
        if len(re.findall(r'\bcmd LC_BUILD_VERSION\b', body)) != 1:
            raise ValueError(f'{path}: member {name} needs exactly one platform record')
    records = collections.Counter(entries)
    print(path.name, len(members), dict(records))
    for platform, version in records:
        if platform != target or tuple(map(int, version.split('.'))) > minimum:
            raise ValueError(f'{path.name}: unexpected platform {platform} or deployment {version}')
    return len(entries)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('sdk',choices=['iphoneos','iphonesimulator'])
    p.add_argument('archives', nargs='+', type=Path)
    args=p.parse_args()
    target={'iphoneos':'2','iphonesimulator':'7'}[args.sdk]
    count=0
    errors=[]
    for path in args.archives:
        try:
            count+=audit(path,target,(17,0,0))
        except (ValueError,subprocess.CalledProcessError) as error:
            errors.append(str(error))
    if errors:
        raise SystemExit('\n'.join(errors))
    print(f'PASS {args.sdk} {len(args.archives)} archives, {count} members, maximum iOS 17.0')
if __name__=='__main__':
    main()
