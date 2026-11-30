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
| `data/structures.json` | Structures on the home page / 홈의 구조 그림 |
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
  "topic": "chromatin",
  "doi": "10.0000/example"
},
```

- `id`: any unique name, using `a-z`, `0-9`, `-` / 겹치지 않는 이름
- `topic`: `chromatin`, `neurodegeneration`, `plant-immunity` or `other` (optional / 생략 가능)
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

Add an entry to `data/structures.json` (`paper` is the paper's `id`), then run
`python3 tools/fetch_structures.py` and commit the new files in `assets/structures/`.
This needs [UCSF ChimeraX](https://www.cgl.ucsf.edu/chimerax/) and Google Chrome on your computer (set `CHIMERAX` or `CHROME` to the program file if they are not found). Building the site needs neither.
구조 그림을 새로 만들 때만 ChimeraX와 Chrome이 필요합니다.
Exactly one entry has `"use": "hero"` (the rotating one). / 회전하는 대표 구조는 하나만 지정합니다.

## If the build fails / 빌드가 실패하면

The message names the file and the problem, often a missing comma or a misspelled file name.
Upper and lower case matter in file names. Run `python3 build.py --check` to check without writing files.
오류 메시지에 파일과 원인이 나옵니다. 파일명의 대소문자도 구분합니다.

## Publishing / 게시하기

Published at <https://pikaia1.github.io/songlab-homepage/> from the repository [pikaia1/songlab-homepage](https://github.com/pikaia1/songlab-homepage). This preview address is hidden from search engines until the real domain is set.

Every change to the `main` branch publishes in a few minutes:
`main` 브랜치를 수정하면 몇 분 뒤 자동으로 게시됩니다.

- **On github.com:** open a file in `data/`, click the pencil icon, edit and **Commit changes**. / `data/` 파일을 열고 연필 아이콘으로 수정한 뒤 **Commit changes**를 누릅니다.
- **On this computer:** run `git pull` first, edit, check with `python3 build.py --check`, then commit and `git push`.

If publishing fails, the **Actions** tab shows the message and the site stays as it was. Everything in the repository is public.
게시에 실패하면 **Actions** 탭에 원인이 표시되고 기존 사이트는 그대로 유지됩니다. 저장소의 모든 내용은 공개됩니다.

## Moving www.song-kaist.org from Wix / 도메인 이전

1. Find out who controls the domain. A check on 2026-11-30 showed Wix nameservers; the registrar was reported as Network Solutions, expiring 2027-09-18. It may be billed through Wix.
2. Write down the current DNS records so you can go back. Seen on 2026-11-30: apex `A` 185.230.63.171, .107, .186; `www` `CNAME` pointing to Wix (`wixdns.net`).
3. Verify the domain in GitHub (your account **Settings → Pages**, add the TXT record shown).
4. In the repository, set **Settings → Pages → Custom domain** to `www.song-kaist.org` **before** changing DNS.
5. Change DNS:
   - `www` `CNAME` → `pikaia1.github.io`
   - apex `A` → 185.199.108.153, 185.199.109.153, 185.199.110.153, 185.199.111.153
   - apex `AAAA` → 2606:50c0:8000::153, 2606:50c0:8001::153, 2606:50c0:8002::153, 2606:50c0:8003::153
   - If Wix does not allow these edits, move the nameservers to another DNS provider.
6. Switch at a quiet time. Returning visitors may see a security error until GitHub issues the HTTPS certificate (minutes to a day). Then turn on **Enforce HTTPS**.
7. Keep the Wix site for a few weeks. Cancel only the website plan, **never the domain registration**.
8. Before switching, check the Wix site for edits made after 2026-11-30 and copy them into `data/`.

## Files

- `build.py`, `templates/`, `assets/css`, `assets/js`: how the site looks. Colors and spacing are set at the top of `assets/css/site.css`.
- `tools/migrate.py`, `tools/verify_migration.py`: the one-time copy from Wix and its content check. The check compares `data/` with the old pages, so it is only meaningful before you edit `data/`. **Do not run `migrate.py --force`** after editing: it overwrites your changes.
- Font: Inter, under the SIL Open Font License (`assets/fonts/OFL.txt`).
- Structure coordinates: [RCSB Protein Data Bank](https://www.rcsb.org/). Cartoon geometry: UCSF ChimeraX.
