<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

## 코드 스타일

- 일반 설명 주석은 줄마다 `//`를 쓰고, 빈 주석 줄과 문장 끝 마침표를 뺀다. JSX 주석, 타입 정보를 담은 JSDoc, 도구 지시 주석에는 해당 문법을 사용한다.
- 조건문과 반복문의 본문은 한 문장이어도 중괄호로 감싼다. 여러 변수는 초기화 순서를 유지하면서 한 선언씩 작성한다.
- 처리 단계와 연속된 제어문을 빈 줄로 구분한다. 별도 처리 뒤에 이어지는 `return`과 줄을 나눈 삼항 대입식 앞뒤에도 빈 줄을 둔다.
- 짧은 호출과 간단한 삼항식은 한 줄로 작성한다. 줄을 나눈 인수, 체인, 연산자의 들여쓰기와 닫는 괄호 위치는 프런트엔드의 Prettier 설정을 따른다.
- 같은 모듈의 import는 묶고, 타입은 `import type` 또는 `type` 지정으로 구분한다.
- 함께 관리하는 상태값은 `as const` 객체에서 타입을 파생시킨다. 여러 곳에서 쓰는 고정 값, 화면 문구, 라벨의 전용 파일은 기존 폴더 아래의 `constants`에 둔다. 한 화면에서만 쓰는 간단한 상수는 그 화면에 둘 수 있다.
