"""Publish immutable images and request a deployment over private S3 using GitHub OIDC."""
import argparse
import hashlib
import json
import re
import subprocess
import time
from pathlib import Path

BUCKET = 'mujuthaek-personal-659355919826-raw'

# The only deployment keys CI may replace. Everything else is create-only, which the deploy role's IAM policy also
# enforces (setup_github_release.py, security audit L-17)
MUTABLE = ('desired.json', 'releases/current.json')

# Host files that only change through a reviewed source install. The manifest records their digests at the release
# commit so the host can report local edits (configuration drift) after each deployment
PERSONAL = Path(__file__).resolve().parents[2] / 'backend/infra/deploy/personal'
HOST_FILES = ('compose.prod.yml', 'nginx/default.conf', 'nginx/acme.conf')

# Characters that would let a host-written string start a new log line, and so a GitHub workflow command
LINE_BREAKS = re.compile(r'[\x00-\x1f\x7f\x85\u2028\u2029]+')


def log_safe(value, limit=200):
    """Host-written text for the public CI log: one line, no workflow command markers, bounded length."""
    text = LINE_BREAKS.sub(' ', str(value))[:limit]

    while '::' in text:
        text = text.replace('::', ': :')

    return text


def file_digest(path):
    # Line endings depend on the machine that packaged the source; the content is what matters
    return hashlib.sha256(Path(path).read_bytes().replace(b'\r\n', b'\n')).hexdigest()


def host_file_digests(base=PERSONAL):
    return {name: file_digest(Path(base) / name) for name in HOST_FILES}


def aws(*args, capture=True):
    return subprocess.run(['aws', *args, '--region', 'ap-northeast-2'], check=True,
                          capture_output=capture, text=True)


def identity(value):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{6,95}', value):
        raise ValueError('Invalid release ID')

    return value


def get(key, destination):
    aws('s3', 'cp', f's3://{BUCKET}/deployments/{key}', str(destination), '--only-show-errors')
    return json.loads(Path(destination).read_text())


def put(key, source, immutable=False):
    if not immutable and key not in MUTABLE:
        raise ValueError('Release objects are create-only; only the request and completion pointers are replaced')

    args = ['s3api', 'put-object', '--bucket', BUCKET, '--key', 'deployments/' + key,
            '--body', str(source), '--server-side-encryption', 'AES256']

    if immutable:
        args += ['--if-none-match', '*']

    aws(*args)


def publish(release, commit, base=None, services=None, frontend=None):
    identity(release)

    if not re.fullmatch('[0-9a-f]{40}', commit):
        raise ValueError('Commit must be a full SHA')

    services = list(('api', 'notification') if services is None else services)

    if not set(services) <= {'api', 'notification'}:
        raise ValueError('Unknown image service')

    images = dict(base['images']) if base else {}

    for service in services:
        tag = f'mujuthaek-personal-{service}:{release}'
        digest = subprocess.run(['docker', 'image', 'inspect', '--format', '{{.Id}}', tag],
                                check=True, capture_output=True, text=True).stdout.strip()
        images[service] = {'tag': tag, 'id': digest}

    digest = None

    if services:
        with Path('images.tar.gz').open('rb') as source:
            digest = hashlib.file_digest(source, 'sha256').hexdigest()

    data = {'format': 2, 'release': release, 'commit': commit, 'images': images,
            'archive_sha256': digest, 'archive_services': services,
            'base_release': base['release'] if base else None, 'frontend': frontend,
            'host_files': host_file_digests()}
    Path('manifest.json').write_text(json.dumps(data))

    if services:
        put(f'releases/{release}/images.tar.gz', 'images.tar.gz', immutable=True)

    put(f'releases/{release}/manifest.json', 'manifest.json', immutable=True)

    return data


def request(release, mode, request_id, expected_base=None):
    identity(release)
    identity(request_id)

    if mode not in ('deploy', 'rollback'):
        raise ValueError('Unknown deployment mode')

    data = get(f'releases/{release}/manifest.json', 'target-release.json')

    if data['release'] != release:
        raise ValueError('Manifest mismatch')

    Path('desired.json').write_text(json.dumps({'release': release, 'mode': mode, 'request': request_id,
                                              'expected_base': expected_base, 'progress_protocol': 1}))
    put('desired.json', 'desired.json')
    started = time.monotonic()
    deadline = started + 38 * 60
    reported = started - 30
    previous_phase = None
    failures = 0
    print('Waiting for the deployment host to acknowledge the release request', flush=True)

    while time.monotonic() < deadline:
        try:
            result = get(f'results/{request_id}.json', 'deployment-result.json')
            failures = 0
        except subprocess.CalledProcessError as error:
            missing = any(code in (error.stderr or '') for code in ('404', 'NoSuchKey', 'Not Found'))
            failures = 0 if missing else failures + 1

            if failures >= 3:
                raise TimeoutError('Cannot read deployment result; inspect server status before retrying') from None

            now = time.monotonic()

            if now - reported >= 30:
                print(f'Host acknowledgement pending ({int(now - started)}s elapsed)', flush=True)
                reported = now

            time.sleep(10)
            continue

        if result.get('request') != request_id:
            raise RuntimeError('Deployment result request mismatch')

        if result.get('status') == 'running':
            if result.get('release') != release:
                raise RuntimeError('Deployment progress release mismatch')

            phase = log_safe(result.get('phase', 'working'), 64)
            now = time.monotonic()

            if phase != previous_phase or now - reported >= 30:
                print(f'Host phase: {phase} ({int(now - started)}s elapsed)', flush=True)
                previous_phase, reported = phase, now

            time.sleep(10)
            continue

        if result.get('request') != request_id or result.get('release') != release or not result.get('ok'):
            raise RuntimeError(f'Deployment failed: {log_safe(result.get("message", "check server journal"))}')

        # json.dumps escapes control characters, so the record stays on one line that starts with '{'
        print(json.dumps(result))
        drift = [name for name in HOST_FILES if name in (result.get('config_drift') or [])]

        if drift:
            print('Warning: host files differ from this release commit (edited on the server or not yet installed): '
                  + ', '.join(drift), flush=True)

        return

    raise TimeoutError('Server did not acknowledge request; inspect status before retrying')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('publish', 'deploy', 'rollback', 'info'))
    parser.add_argument('release')
    parser.add_argument('--commit')
    parser.add_argument('--request')
    args = parser.parse_args()

    if args.action == 'publish':
        publish(args.release, args.commit)
    elif args.action == 'info':
        identity(args.release)
        get(f'releases/{args.release}/manifest.json', 'target-release.json')
    else:
        request(args.release, args.action, args.request)
