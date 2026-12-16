import contextlib
import io
import unittest
from unittest.mock import patch

from gradle_check import CHECK, main

LIMIT = ("  > Could not GET 'https://repo.maven.apache.org/maven2/org/springframework/boot/"
         "spring-boot-gradle-plugin/4.1.2/spring-boot-gradle-plugin-4.1.2.pom'. "
         "Received status code 429 from server: Too Many Requests\n")


class GradleCheckTests(unittest.TestCase):
    def run_check(self, log, code, retry=None):
        with patch('gradle_check.subprocess.Popen') as first, patch('gradle_check.time.sleep') as delay, \
                patch('gradle_check.subprocess.call', return_value=retry) as second, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            build = first.return_value.__enter__.return_value
            build.returncode = code
            build.stdout = io.StringIO(log)
            self.assertEqual(main(), code if retry is None else retry)
            self.assertIn(log, output.getvalue())
            if retry is None:
                delay.assert_not_called()
                second.assert_not_called()
            else:
                delay.assert_called_once_with(30)
                second.assert_called_once_with((*CHECK, '--max-workers=2'))

    def test_retries_once_and_preserves_the_last_result(self):
        self.run_check(LIMIT, 1, 0)
        self.run_check(LIMIT.replace('GET', 'HEAD'), 1, 1)

    def test_does_not_retry_other_failures_or_an_already_started_check(self):
        for log in (LIMIT.replace('429', '503'), LIMIT.replace('repo.maven.apache.org', 'example.org'),
                    'Dependency verification failed\n' + LIMIT, '> Task :test FAILED\n' + LIMIT):
            with self.subTest(log=log):
                self.run_check(log, 1)
        self.run_check(LIMIT, 0)
        self.run_check(LIMIT, 130)
