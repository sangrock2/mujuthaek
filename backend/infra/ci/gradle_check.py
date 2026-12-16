"""Gradle 설정 중 Maven Central이 요청을 제한한 경우에만 한 번 재시도한다."""
import re
import subprocess
import sys
import time

CHECK = (
    'bash', './gradlew', '--no-daemon', '--stacktrace', '--console=plain',
    'check', 'securityDependencyInventory', '--init-script', '../../infra/security/dependencies.init.gradle',
)
RATE_LIMIT = re.compile(
    r"Could not (?:GET|HEAD) 'https://repo\.maven\.apache\.org/maven2/[^'\s]+'\. "
    r"Received status code 429 from server:"
)


def main():
    limited = False
    can_retry = True
    with subprocess.Popen(CHECK, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace') as build:
        for line in build.stdout:
            print(line, end='', flush=True)
            limited |= bool(RATE_LIMIT.search(line))
            if line.startswith('> Task ') or 'Dependency verification failed' in line:
                can_retry = False

    # 이미 시작한 테스트 또는 의존성 검증 실패는 재실행으로 덮지 않는다.
    if build.returncode != 1 or not limited or not can_retry:
        return build.returncode

    print('Maven Central HTTP 429. 30초 후 Gradle 동시 작업을 2개로 제한해 한 번 더 실행합니다.', flush=True)
    time.sleep(30)
    return subprocess.call((*CHECK, '--max-workers=2'))


if __name__ == '__main__':
    sys.exit(main())
