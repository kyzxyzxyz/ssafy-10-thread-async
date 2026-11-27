# 10-pjt : Django 비동기 요청과 응답

AI 기반 도서 분석과 창작 지원 통합 솔루션 서비스 **ThRead** 의 10회차 관통 프로젝트입니다.
JavaScript(Axios) 클라이언트가 Django 서버에 직접 요청을 보내 **새로고침 없이** 데이터를 주고받도록 구현했습니다.

## 실행 방법

```bash
cd skeleton
python -m venv venv
source venv/Scripts/activate        # Windows Git Bash (PowerShell: venv\Scripts\Activate.ps1)
pip install -r requirements.txt
cp .env.sample .env                 # GMS_KEY 입력 (없어도 동작, 아래 F1005 참고)
python manage.py migrate
python manage.py loaddata categories.json books.json
python manage.py runserver
```

테스트: `python manage.py test books`

## 요구사항 구현 현황

| 번호 | 요구사항 | 우선순위 | 상태 |
| --- | --- | --- | --- |
| NF1001 | Git 활용 프로젝트 관리 | 필수 | ✅ |
| F1001 | 유저 팔로우 | 필수 | ✅ |
| F1002 | 쓰레드 좋아요 | 필수 | ✅ |
| F1003 | 댓글 작성 및 삭제 | 필수 | ✅ |
| F1004 | 도서 분류 필터링 | 필수 | ✅ |
| F1005 | AI 도서 추천 | 심화 | ✅ |

## 주요 기능

### F1001 유저 팔로우 — `POST /accounts/<user_pk>/follow/`
- `accounts/views.py` `follow` : 팔로우 토글 후 `{is_followed, followers_count, followings_count}` JSON 응답
- 비로그인 401, 자기 자신 팔로우 시 400 응답
- `profile.html` : 팔로잉/팔로워 수와 Follow/Unfollow 버튼 출력, 버튼 클릭 시 Axios 로 요청 후 DOM 만 갱신
- 본인 프로필에서는 팔로우 버튼이 보이지 않음

### F1002 쓰레드 좋아요 — `POST /books/<book_pk>/thread/<thread_pk>/likes/`
- `likes` view : 좋아요 토글 후 `{is_liked, likes_count}` JSON 응답 (비로그인 401)
- `thread_detail.html` : 좋아요 수 / 좋아요·좋아요 취소 버튼을 비동기로 갱신

### F1003 댓글 작성 및 삭제
- `POST /books/<book_pk>/comment/<thread_pk>/create/` : `CommentForm` 검증 후 생성, 201 + 댓글 JSON 응답
- `POST /books/<book_pk>/comment/<comment_pk>/delete/` : 작성자만 삭제 가능 (타인 403)
- 새 댓글은 `insertAdjacentHTML` 로 목록에 추가, 삭제 버튼은 **이벤트 위임**을 사용해 비동기로 추가된 댓글에도 동작
- 사용자 입력을 `innerHTML` 로 삽입하므로 HTML 이스케이프 처리 (XSS 방지)

### F1004 도서 분류 필터링 — `GET /books/filter-category/?category=<name>`
- `index` view : 첫 접속 시 전체 도서 출력 (`?category=` 쿼리로도 필터 가능 → JS 미동작 환경 대비)
- `filter_category` view : 분류명으로 필터링한 도서 목록 JSON 응답 (빈 값이면 전체)
- 분류 메뉴를 Bootstrap `nav-pills` 로 재구성, 선택된 분류 강조
- 스켈레톤 JS 의 `${book.description|truncatechars:180}` 는 Django 템플릿 필터가 JS 안에서 동작하지 않아 문법 오류가 발생 → JS `truncate()` 함수로 대체

### F1005 AI 도서 추천 (심화)
- `GET /books/<book_pk>/recommend/` : 해당 도서와 유사한 도서 6권 (도서 상세 페이지 하단)
- `GET /books/recommend/` : 로그인 사용자 맞춤 추천 6권 (내 프로필 페이지 하단)

#### 추천 알고리즘 (`skeleton/books/recommend.py`)
1. **도서 벡터화** — `제목 + 부제 + 분류 + 저자 + 소개` 텍스트를 벡터로 변환
   - `GMS_KEY` 가 있으면 GMS(OpenAI) `text-embedding-3-small` 임베딩(1536차원) 사용.
     947권을 100권 단위로 배치 요청하고 `books/cache/embeddings.json` 에 텍스트 해시와 함께 캐시하여 **최초 1회만 API 호출** (크레딧 절약, 도서 정보가 바뀐 경우만 재계산)
   - 키가 없거나 API 호출이 실패하면 **문자 bi-gram TF-IDF** 로 자동 대체. 한국어는 조사·어미 변형이 많아 단어 단위보다 문자 bi-gram 이 견고하며, 외부 라이브러리 없이 동작
2. **유사 도서 추천** — 대상 도서 벡터와 나머지 도서 간 **코사인 유사도** 상위 N개
3. **사용자 맞춤 추천**
   - 사용자가 작성한 쓰레드 + 좋아요한 쓰레드의 도서 벡터를 평균 내어 "취향 벡터" 생성
   - 취향 벡터와 코사인 유사도를 계산하고, 사용자의 **관심 장르** 도서에는 +0.05 가산점
   - 이미 접한 도서는 제외
   - 활동 기록이 없으면 관심 장르 도서 중 평점순, 관심 장르도 없으면 전체 인기(평점) 도서로 cold-start 처리

예) 『소년이 온다』 상세 페이지 → 『작별하지 않는다』, 『여수의 사랑』 등 한강 작가의 작품이 상위 추천됨

### 기타 개선
- 쓰레드 작성 시 AI 커버 이미지 생성(`generate_image_with_openai`)이 실패해도 쓰레드는 정상 저장되도록 예외 처리
- 커버 이미지 생성(약 30초) 동안 전송 버튼 스피너·경과 시간 로딩 표시, 중복 제출 방지
- 존재하지 않는 객체 요청 시 500 대신 404 (`get_object_or_404`)

## 실행 결과

### F1001 유저 팔로우
`demo2` 로 로그인하여 `demo1` 프로필에서 Follow 클릭 → 새로고침 없이 팔로워 수 0 → 1, 버튼이 Unfollow 로 변경

| 팔로우 전 | 팔로우 후 |
| --- | --- |
| ![F1001 팔로우 전](docs/F1001_before.jpg) | ![F1001 팔로우 후](docs/F1001_after.jpg) |

### F1002 쓰레드 좋아요
좋아요 클릭 → 새로고침 없이 좋아요 수 0 → 1, 버튼이 "좋아요 취소" 로 변경

| 좋아요 전 | 좋아요 후 |
| --- | --- |
| ![F1002 좋아요 전](docs/F1002_before.jpg) | ![F1002 좋아요 후](docs/F1002_after.jpg) |

### F1003 댓글 작성 및 삭제
댓글 2개 작성 → 목록과 댓글 수가 비동기로 갱신, 두 번째 댓글 삭제 → 해당 댓글만 제거

| 댓글 작성 | 댓글 삭제 |
| --- | --- |
| ![F1003 댓글 작성](docs/F1003_create.jpg) | ![F1003 댓글 삭제](docs/F1003_delete.jpg) |

### F1004 도서 분류 필터링
첫 접속 시 전체 도서 출력 → "경제/경영" 선택 시 URL 변경·새로고침 없이 해당 분류 도서(67권)만 출력

| 분류 선택 전 (전체) | 분류 선택 후 (경제/경영) |
| --- | --- |
| ![F1004 분류 선택 전](docs/F1004_before.jpg) | ![F1004 분류 선택 후](docs/F1004_after.jpg) |

### F1005 AI 도서 추천
GMS 임베딩(`text-embedding-3-small`) 기반 추천

| 도서 상세 — 이 책과 비슷한 도서 (『소년이 온다』) | 프로필 — 사용자 맞춤 추천 (`demo2`) |
| --- | --- |
| ![F1005 유사 도서 추천](docs/F1005_book.jpg) | ![F1005 사용자 맞춤 추천](docs/F1005_user.jpg) |

### 쓰레드 AI 커버 이미지 생성
쓰레드 작성 시 생성 중 로딩 표시 → 내용 기반으로 생성된 커버 이미지

| 생성 중 로딩 표시 | 생성된 커버 이미지 |
| --- | --- |
| ![쓰레드 작성 로딩](docs/thread_loading.jpg) | ![쓰레드 커버 이미지](docs/thread_cover.jpg) |

## 프로젝트 관리 (NF1001)

### Branch 운영 (실제)
| branch | 용도 |
| --- | --- |
| `master` | 유일하게 사용한 branch. 스켈레톤 위에 전체 기능 구현, 문서 작성까지 모두 이 branch 에 직접 커밋 후 push |

이번 프로젝트에서는 별도의 기능 branch 를 만들지 않았습니다.
작업 기간이 짧고, 한 명이 로컬에서 구현한 결과를 바로 반영하는 방식으로 진행했기 때문입니다.
그 결과 branch 간 충돌은 없었지만, Merge Request 를 통한 코드 리뷰 과정도 거치지 못했습니다.

### Commit 메시지 규칙
```
<type>(<요구사항번호>): <내용>

feat(F1001): 유저 팔로우 비동기 처리 구현
fix(F1004): 필터링 JS 에서 truncatechars 문법 오류 수정
docs: README 실행 방법 추가
```
| type | 의미 |
| --- | --- |
| feat | 기능 추가 |
| fix | 버그 수정 |
| refactor | 동작 변화 없는 코드 개선 |
| style | UI/스타일 변경 |
| test | 테스트 추가 |
| docs | 문서 |

- commit 시점: 하나의 요구사항(또는 의미 있는 단위) 이 동작하는 상태가 되었을 때

### 원칙 점검 (프로젝트 종료 시)
| 원칙 | 지켜졌는가 | 내용 |
| --- | --- | --- |
| commit 메시지에 type 표기 | ✅ | 모든 commit 이 `feat` / `docs` 로 시작 |
| 요구사항 번호 표기 | △ | 첫 commit 은 F1001~F1005 를 한 번에 묶어 `feat:` 본문에 나열 — 요구사항별로 commit 을 나누지 못함 |
| 요구사항 번호의 정확성 | ❌ | 쓰레드 커버 이미지 로딩 표시 commit 을 `feat(F1005)` 로 표기했으나, F1005 는 도서 추천이므로 번호가 맞지 않음 |
| 의미 있는 단위로 commit | △ | 기능 구현 이후 문서 작업은 단위별로 나뉘었지만, 핵심 기능 5개가 하나의 commit 에 들어감 |
| 기능 branch / Merge Request | ❌ | 사용하지 않음 (위 "Branch 운영" 참고) |

### 다음 프로젝트에서 적용할 branch 전략 (GitHub Flow 기반)
| branch | 용도 |
| --- | --- |
| `master` | 제출 가능한 상태만 유지, 직접 push 금지 |
| `feature/<요구사항번호>-<기능>` | 기능 개발 (예: `feature/F1001-follow`) |
| `fix/<내용>` | 버그 수정 |
| `docs/readme` | README 작성 |

- 요구사항 하나당 branch 하나 → 작업 완료 후 Merge Request → 팀원 리뷰 후 `master` 병합
- 요구사항별로 commit 을 나누어 번호가 commit 과 1:1 로 대응되도록 함
- 충돌 발생 시 원인(같은 파일·같은 영역 동시 수정 등) 을 분석하여 트러블슈팅에 기록

### GitLab commit 내역
![GitLab commit 내역](docs/gitlab_commits.png)

### 트러블슈팅

| # | 문제 | 원인 | 해결 |
| --- | --- | --- | --- |
| 1 | 분류 필터링 클릭 시 JS 문법 오류로 목록이 갱신되지 않음 | 스켈레톤 `index.html` 의 `${book.description\|truncatechars:180}` — Django 템플릿 필터는 서버 렌더링 시에만 동작하므로 Axios 응답을 다루는 JS 에서는 `\|` 와 `:` 가 문법 오류가 됨 | JS `truncate()` 함수로 대체, `innerHTML` 삽입 전 `escapeHtml()` 로 이스케이프 |
| 2 | 좋아요 영역 이후 레이아웃이 어긋남 | 스켈레톤 `thread_detail.html` 의 좋아요 영역 `<div>` 가 닫히지 않은 채 제공됨 | 좋아요 UI 를 구현하면서 `</div>` 를 닫아 구조 정리 |
| 3 | 비로그인 상태에서 좋아요·댓글 요청 시 Axios 가 로그인 페이지 HTML 을 받음 | `@login_required` 는 302 리다이렉트를 반환 → Axios 가 리다이렉트를 따라가 200 HTML 응답으로 처리 | 비동기 view 는 데코레이터 대신 직접 인증을 확인해 JSON 401 반환, 권한 없는 삭제는 403 반환 |
| 4 | `GMS_KEY` 미설정 시 쓰레드 작성이 500 에러로 실패 | `thread_create` 에서 AI 커버 이미지 생성(`generate_image_with_openai`) 예외가 처리되지 않음 | `try/except` 로 감싸 이미지 생성이 실패해도 쓰레드는 저장되도록 수정 |
| 5 | API 키가 없으면 추천 기능 자체를 쓸 수 없음 | 임베딩 API 에만 의존하는 구조 | 키가 없거나 호출 실패 시 문자 bi-gram TF-IDF 로 자동 대체, 임베딩은 파일 캐시로 최초 1회만 호출 |
| 6 | 쓰레드 작성 후 30초 넘게 화면 변화가 없어 멈춘 것처럼 보이고, 버튼을 다시 누를 수 있음 | 커버 이미지 생성(텍스트 → 키워드 → 이미지) 이 동기 요청 안에서 수행됨 | 제출 시 버튼 비활성화·스피너·경과 시간 로딩 표시 추가 |
| 7 | `pip install` 후에도 `ModuleNotFoundError` 발생 | `pip` 명령이 다른 버전(Python 3.9) 의 pip 를 가리켜 실제 실행하는 Python 3.11 에 설치되지 않음 | `python -m pip` 사용, 프로젝트는 `venv` 로 인터프리터를 고정 |
| 8 | 제출하면 안 되는 파일이 저장소에 포함될 위험 | 대외비 명세서 PDF, API 키가 든 `.env`, `db.sqlite3`, `venv/`, 생성 이미지(`media/`), 임베딩 캐시(약 29MB) 가 프로젝트 폴더에 함께 존재 | `.gitignore` 에 등록하고, 커밋 전 `git status` 로 스테이징 목록 확인 |

> branch 운영 중 충돌은 발생하지 않았습니다. 이번에는 `master` 에 직접 커밋했기 때문이며, 다음 프로젝트에서는 기능별 branch 와 Merge Request 를 적용할 예정입니다.

## 학습 내용
- **AJAX / JSON** : `JsonResponse` 로 데이터만 응답하고, 클라이언트(Axios) 가 응답을 받아 DOM 의 필요한 부분만 갱신
- **CSRF** : 비동기 POST 요청 시 `X-CSRFToken` 헤더에 `csrfmiddlewaretoken` 값을 담아 전송
- **인증 처리** : 비동기 요청에서 `@login_required` 는 로그인 페이지로 302 리다이렉트하므로, JSON 401 응답을 직접 반환하여 클라이언트가 처리하도록 구성
- **N:1** : `Comment → Thread`, `Thread → Book`, `Book → Category` (ForeignKey, `related_name`)
- **N:M** : `Thread.likes ↔ User`, `User.followings ↔ User` (`symmetrical=False` 자기 참조), `User.interested_genres ↔ Category`
- **이벤트 위임** : 동적으로 생성되는 요소(댓글 삭제 버튼) 는 부모 요소에 이벤트를 등록
- **임베딩 & 코사인 유사도** : 텍스트를 벡터 공간에 표현하여 의미적 유사도로 도서를 추천

## 느낀 점

### 최기영
> 담당: F1001 유저 팔로우, F1004 도서 분류 필터링, F1005 도서 추천

- 지금까지는 form 을 제출하면 서버가 페이지 전체를 다시 그려 주는 방식에만 익숙했는데, 이번에 `JsonResponse` 로 데이터만 내려주고 화면은 JavaScript 가 필요한 부분만 바꾸도록 나누어 보니 서버와 클라이언트의 역할이 훨씬 분명하게 보였다.
- 스켈레톤의 필터링 코드에서 `${book.description|truncatechars:180}` 때문에 오류가 났는데, Django 템플릿 필터는 서버에서 렌더링될 때만 동작하고 Axios 로 받은 데이터를 다루는 JS 안에서는 쓸 수 없다는 것을 알게 됐다. "이 코드가 서버에서 실행되는지, 브라우저에서 실행되는지" 를 항상 구분해야 한다는 점을 배웠다.
- 팔로우는 `symmetrical=False` 인 자기 참조 N:M 관계라 `followings` 와 `followers` 의 방향이 헷갈렸는데, ERD 를 다시 보며 "내가 상대의 `followers` 에 추가된다" 로 정리하고 나서야 정확히 구현할 수 있었다.
- 추천 기능은 처음에 임베딩만 생각했지만, API 키가 없거나 호출이 실패하면 기능이 통째로 멈춘다는 점이 마음에 걸려 TF-IDF 대체 경로를 만들었다. 두 방식을 비교해 보니 TF-IDF 는 같은 작가의 책을 찾는 데는 괜찮았지만 유사도 수치가 10%대로 낮았고, 임베딩은 60% 안팎으로 의미적인 유사성을 훨씬 잘 잡아냈다. 947권 임베딩을 매번 계산하지 않도록 캐시를 둔 것도 크레딧을 아끼는 데 중요했다.

### 최재호
> 담당: F1002 쓰레드 좋아요, F1003 댓글 작성 및 삭제, 쓰레드 커버 이미지 로딩 표시

- 일반 form 은 `{% csrf_token %}` 만 넣으면 되지만, Axios 로 보내는 POST 요청은 토큰을 `X-CSRFToken` 헤더에 직접 담아야 한다. 이를 빠뜨리면 403 이 난다는 것을 확인하면서, Django 가 왜 CSRF 를 검사하는지와 두 방식에서 토큰이 전달되는 경로의 차이를 이해하게 됐다.
- `@login_required` 를 비동기 view 에 그대로 붙이면 로그인 페이지로 302 리다이렉트가 일어나 Axios 가 HTML 을 받아 버린다. 그래서 비로그인은 401, 남의 댓글 삭제는 403 처럼 상황에 맞는 상태 코드를 JSON 으로 돌려주고 클라이언트에서 처리하도록 바꿨는데, 상태 코드가 서버와 클라이언트 사이의 약속이라는 걸 실감했다.
- 비동기로 새로 추가한 댓글은 페이지 로드 시점에 없던 요소라, 버튼마다 이벤트를 등록하는 방식으로는 삭제 버튼이 동작하지 않는다. 그래서 부모인 댓글 목록에 이벤트를 위임하는 방식으로 구현했고, 이 과정에서 DOM 이벤트 버블링을 제대로 공부하게 됐다. 또 사용자가 입력한 댓글을 `innerHTML` 로 넣을 때 이스케이프하지 않으면 스크립트가 실행될 수 있다는 점도 알게 되어 XSS 방지 처리를 넣었다.
- AI 커버 이미지 생성에 30초 넘게 걸리는데 화면에 아무 변화가 없으니 사용자 입장에서는 멈춘 것처럼 보였다. 로딩 표시와 경과 시간, 중복 제출 방지를 추가하면서 기능이 "동작하는 것" 과 "사용자가 안심하고 쓸 수 있는 것" 은 다르다는 걸 느꼈다.

### 함께
- 커밋 메시지에 요구사항 번호를 붙이는 규칙을 정해 두니 어떤 커밋이 어떤 기능인지 바로 찾을 수 있었다. 다만 이번에는 `master` 에 바로 커밋했는데, 다음 프로젝트에서는 처음부터 기능별 branch 와 Merge Request 를 적용해 리뷰 과정까지 지켜 보고 싶다.
- 생성형 AI 를 활용해 코드 초안과 아이디어를 빠르게 얻을 수 있었지만, 스켈레톤의 버그나 인증 처리처럼 직접 실행해 보고 원인을 따져 봐야 알 수 있는 부분이 많았다. AI 의 결과를 그대로 쓰기보다 이해하고 검증하는 과정이 결국 가장 많이 배운 시간이었다.
