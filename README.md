# Song Lab website

Static English and Korean website for the Song Laboratory, KAIST.
연구실 홈페이지(영문/국문). 내용은 `data/` 폴더의 파일만 고치면 됩니다.

## Preview on your computer / 미리보기

```
python3 build.py
python3 -m http.server 8931 -d dist
```

Open <http://localhost:8931>. 브라우저에서 위 주소를 여세요. 내용을 고친 뒤에는 `python3 build.py`를 다시 실행합니다.

## Where the content is / 내용 위치

| File | Content / 내용 |
|---|---|
| `data/people.json` | Current members / 현재 구성원 |
| `data/alumni.json` | Alumni / 졸업생 |
| `data/publications.json` | Papers, newest first / 논문(최신순) |
| `data/research.json` | Research descriptions / 연구 소개 |
| `data/photos.json` | Group photos / 단체 사진 |
| `data/structures.json` | Structures: home page and Structural Gallery / 홈과 구조 갤러리의 구조 그림 |
| `data/site.json` | Address, phones, links, home photo / 주소, 전화, 링크 |
| `data/ui.json` | Menu and button words / 메뉴와 버튼 문구 |
| `assets/img/` | Images / 이미지 |

## How to edit / 수정 방법

Copy an existing entry, then change it. Entries are separated by commas, with **no comma after the last one**.
기존 항목을 복사해서 고치세요. 항목 사이에는 쉼표를 넣고, **마지막 항목 뒤에는 쉼표를 넣지 않습니다.**

### Add a paper / 논문 추가

Put it at the top of `data/publications.json` / 파일 맨 위에 넣습니다.

```json
{
  "id": "kim-2027",
  "year": "2027",
  "citation": "Kim, A., Song, J.J. Title of the paper. Journal (2027).",
  "journal": "Journal",
  "topic": "chromatin",
  "doi": "10.0000/example"
},
```

- `id`: any unique name, using `a-z`, `0-9`, `-` / 겹치지 않는 이름
- `topic`: `chromatin`, `neurodegeneration`, `plant-immunity` or `other` (optional / 생략 가능)
- `journal`: the journal name exactly as written in `citation`; it is shown in bold, as is "Song, J.J." (optional) / 인용문에 쓴 그대로의 학술지명. 굵게 표시됩니다.
- `doi`, `cover`: optional / 생략 가능. `"cover": {"src": "img/covers/name.jpg"}`

### Add a member / 구성원 추가

```json
{
  "id": "gildong-hong",
  "role": "student",
  "name": "Gildong Hong",
  "name_ko": "홍길동",
  "title": {"en": "Graduate Student", "ko": "대학원생"},
  "email": "id@kaist.ac.kr",
  "photo": {"src": "img/people/gildong-hong.jpg"},
  "bio": {"en": "Gildong is a graduate student at KAIST.", "ko": "KAIST 대학원생."}
}
```

- `role`: `pi`, `research-faculty`, `postdoc`, `student`, `technician`, `admin`
- `name_ko`, `photo`, `bio` and any `"ko"` text are optional. Without Korean, English is shown. / 국문이 없으면 영문이 표시됩니다.

When someone leaves, remove them here and add a line to `data/alumni.json`:
졸업하면 위에서 지우고 `data/alumni.json`에 추가합니다.

```json
{"name": "Gildong Hong", "degree": "Ph.D.", "year": 2027, "now": "Postdoctoral Fellow, ..."}
```

### Add a photo / 사진 추가

1. Shrink it first, using a lowercase file name / 먼저 크기를 줄이고 소문자 파일명을 씁니다:
   `sips -s format jpeg -Z 1600 original.jpg --out assets/img/photos/lab-2027.jpg`
2. Add to the top of `data/photos.json`:
   `{"caption": {"en": "Jeju, 2027", "ko": "2027년 제주"}, "images": [{"src": "img/photos/lab-2027.jpg"}]},`

**Location data / 위치 정보:** phone photos can contain where they were taken. The build warns about this. Remove it before publishing (macOS Preview: Tools → Show Inspector → GPS → Remove Location Info).
휴대폰 사진에는 촬영 위치가 들어 있을 수 있습니다. 빌드할 때 경고가 나오면 게시 전에 지우세요.

### Add a structure / 구조 추가

The gallery normally shows one representative structure per paper. / 보통 논문당 대표 구조 하나만 올립니다.
Add an entry to `data/structures.json` (`paper` is the paper's `id`), then run
`python3 tools/fetch_structures.py` and commit the new files in `assets/structures/`.
This needs [UCSF ChimeraX](https://www.cgl.ucsf.edu/chimerax/) and Google Chrome on your computer (set `CHIMERAX` or `CHROME` to the program file if they are not found). Building the site needs neither.
구조 그림을 새로 만들 때만 ChimeraX와 Chrome이 필요합니다.
Exactly one entry has `"use": "hero"` (the rotating one). / 회전하는 대표 구조는 하나만 지정합니다.
`"featured"` shows on the home page and in the Structural Gallery, `"gallery"` only in the gallery. / `featured`는 홈과 갤러리에, `gallery`는 갤러리에만 표시됩니다.

## If the build fails / 빌드가 실패하면

The message names the file and the problem, often a missing comma or a misspelled file name.
Upper and lower case matter in file names. Run `python3 build.py --check` to check without writing files.
오류 메시지에 파일과 원인이 나옵니다. 파일명의 대소문자도 구분합니다.

## Publishing / 게시하기

Published at <https://www.song-kaist.org> from the repository [pikaia1/songlab-homepage](https://github.com/pikaia1/songlab-homepage).
<https://www.song-kaist.org>에 게시됩니다.

Every change to the `main` branch publishes in a few minutes:
`main` 브랜치를 수정하면 몇 분 뒤 자동으로 게시됩니다.

- **On github.com:** open a file in `data/`, click the pencil icon, edit and **Commit changes**. / `data/` 파일을 열고 연필 아이콘으로 수정한 뒤 **Commit changes**를 누릅니다.
- **On this computer:** run `git pull` first, edit, check with `python3 build.py --check`, then commit and `git push`.

If publishing fails, the **Actions** tab shows the message and the site stays as it was. Everything in the repository is public.
게시에 실패하면 **Actions** 탭에 원인이 표시되고 기존 사이트는 그대로 유지됩니다. 저장소의 모든 내용은 공개됩니다.

## Domain / 도메인

`www.song-kaist.org` moved from Wix to GitHub Pages on 2026-12-01. The DNS records are still edited in Wix (**Domains → Domain Actions → Manage DNS Records**).
2026-12-01에 도메인을 Wix에서 GitHub Pages로 옮겼습니다. DNS 설정은 계속 Wix에서 관리합니다.

| Record | Host name | Value |
|---|---|---|
| `CNAME` | `www` | `pikaia1.github.io` |
| `A` (four) | empty | 185.199.108.153, 185.199.109.153, 185.199.110.153, 185.199.111.153 |
| `TXT` | `_github-pages-challenge-pikaia1` | the code shown by GitHub |

- Keep all of these, including the `TXT` record, which keeps the domain verified. / `TXT` 레코드를 포함해 모두 유지하세요.
- **Never cancel or let lapse the domain registration** (registrar Network Solutions, expiry seen on 2026-12-01: 2027-09-18). Check that it is billed separately before cancelling any Wix website plan. / **도메인 등록은 해지하지 마세요.** Wix 요금제를 해지하기 전에 도메인이 별도로 결제되는지 확인하세요.
- GitHub renews the HTTPS certificate by itself while the records stay as above.
- To go back to Wix: restore `www` `CNAME` → `cdn3.wixdns.net` and apex `A` → 185.230.63.186, .107, .171; remove the custom domain in the repository's **Settings → Pages**; then run **Actions → Deploy website → Run workflow**.
- After changing or removing the custom domain, run that workflow again so the pages are rebuilt for the new address.

## Files

- `build.py`, `templates/`, `assets/css`, `assets/js`: how the site looks. Colors and spacing are set at the top of `assets/css/site.css`.
- `tools/migrate.py`, `tools/verify_migration.py`: the one-time copy from Wix and its content check. The check compares `data/` with the old pages, so it is only meaningful before you edit `data/`. **Do not run `migrate.py --force`** after editing: it overwrites your changes.
- Font: Inter, under the SIL Open Font License (`assets/fonts/OFL.txt`).
- Structure coordinates: [RCSB Protein Data Bank](https://www.rcsb.org/). Cartoon geometry: UCSF ChimeraX.
