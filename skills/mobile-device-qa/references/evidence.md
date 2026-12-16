# 회귀 계획과 보고서 검사

Author: JunyoungJung · 2026-12-16

플러그인 루트에서 실행한다. 도구는 기기를 조작하거나 프로젝트 지식·보고서를 수정하지 않는다. 결과는 표준 출력으로만 반환한다. Markdown 보고서 검사에는 requirements.txt의 markdown-it-py와 Pillow가 필요하다.

## 1. 회귀 계획

```bash
QA=skills/mobile-device-qa/scripts/qa_evidence.py
python3 -B "$QA" plan --project "$PROJECT_DIR"
python3 -B "$QA" plan --project "$PROJECT_DIR" --query "로그인"
python3 -B "$QA" plan --project "$PROJECT_DIR" --previous "$PREVIOUS_RUN" --build "$BUILD"
```

project_store.py와 같은 키로 project-qa.md, knowledge.md, flows/index.md를 조회한다. 실패·회귀 관련 문장의 위치와 카탈로그의 verified 행을 검토 후보로만 반환한다. ID·위치로 원문과 계약을 확인하고 앱·플랫폼·환경·시작 상태·화면 구조·파일 revision이 맞을 때만 사용한다. 맞지 않으면 재검증으로 돌린다. 검색어는 문장과 이전 사례 ID를 각각 필터링한다.

이전 실행 기록을 지정하면 실패·미검증·준비 필요 및 판정 누락 건을 다시 확인한다. 빌드를 지정하면 해당 빌드와 다른 이전 통과 건도 추가한다. 서로 다른 빌드의 대상들은 각 실행 범위에 맞춰 결과를 검토한다. 다른 프로젝트의 실행 기록은 거부한다.

## 2. 로컬 실행 기록

작업별 검증된 출력 경로에 run.json을 작성한다. 공유 파일에는 포함하지 않는다. project는 plan 결과의 project 키다. 대상마다 고유한 별칭으로 플랫폼·기기 유형·방향·설치 빌드를 묶는다. 빌드는 동일 버전의 재빌드를 구분할 수 있는 식별자를 쓴다. 기기 고유 ID·계정·토큰·원문 로그는 넣지 않는다.

아래는 데이터 형태를 보여주는 합성 사례다. 실제 실행에서는 각 이미지·GIF가 확정된 시점에 `shasum -a 256`으로 얻은 소문자 해시와 그 시점의 설치 빌드를 기록한다. 나중에 보고서에 맞춰 해시를 다시 쓰지 않는다.

```json
{
  "schema": 1,
  "project": "sample-0123456789ab",
  "targets": {
    "tablet": {"platform":"iOS","device":"iPad","orientation":"portrait","build":"102"},
    "phone": {"platform":"Android","device":"phone","orientation":"landscape","build":"85"}
  },
  "cases": {
    "LOGIN-01": {
      "tablet": {"status":"pass","assets":[
        {"stage":"final","path":"assets/home.png","build":"102","sha256":"0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"}
      ]},
      "phone": {"status":"blocked","reason":"기기 연결 불가"}
    }
  },
  "gif_omission": "사용자가 정지 화면만 요청함"
}
```

- 판정은 pass, fail, blocked, untested 중 하나다. 마지막 두 값에는 reason을 넣는다. pass·fail에는 최종 근거가 필요하다. 확보할 수 없으면 확인 가능한 관찰과 미확보 사유를 보고하고 자동 근거 검사 결과는 미완료로 남긴다.
- 수정 전후가 있는 대상은 before_build를 지정하고 before·final 파일을 구분한다. 서로 다른 비교 조건은 별도 대상 키로 나눈다. 디자인 기준 원본은 reference로 표시한다. 최종 판정에 사용하는 겹침·차이 이미지도 해당 입력 빌드와 함께 기록한다.
- assets의 path는 보고서 기준 실제 상대 경로다. Markdown에서 공백은 %20으로 인코딩한다. GIF 자체도 assets에 포함한다. 대표 GIF를 확보할 수 없거나 생략 요청을 받은 경우에만 gif_omission에 사유를 적는다.

## 3. 판정 표와 확장 후보

```bash
python3 -B "$QA" matrix "$RUN_JSON"
python3 -B "$QA" matrix "$RUN_JSON" --workflows
```

출력된 Markdown 표를 보고서에 포함한다. 누락된 조합은 미검증으로 표시한다. --workflows는 [WF-01~10](../../../docs/workflow-extensions.md)을 모두 표시한다. 해당 ID로 실행한 결과만 넣는다. 실제 앱 입력 경로·외부 관찰·종료 조건·복원과 근거를 확인하고 [재사용 절차](reusable-flows.md)대로 해당 프로젝트의 해당 범위만 승격한다. 행의 통과만으로 전역 verified 상태를 부여하지 않는다.

## 4. 전달 전 검사

```bash
python3 -B "$QA" check "$REPORT"
python3 -B "$QA" check "$REPORT" --run "$RUN_JSON"
```

첫 명령은 본문·표·참조형 Markdown의 상대 링크와 이미지 파일, 디코딩, GIF 프레임 수를 확인한다. 파일은 보고서 폴더 아래에 두고 심볼릭 링크를 사용하지 않는다. 원격 문서와 페이지 내부 앵커의 도달 여부, HTML은 검사하지 않는다. 두 번째 명령은 실행 기록의 판정 누락, 첨부 대응, 단계별 빌드와 해시까지 대조한다. 실행 기록이 없으면 builds는 not_checked다.

종료 코드 0은 요청한 검사 통과, 1은 근거 불일치, 2는 입력 또는 실행 오류다. matched는 기록과 파일의 일치만 뜻한다. 설치 출처, 본문 판정과 캡처 내용, 개인정보 가림, GIF 동작, 서버 반영은 메인이 별도로 확인한다. 검사 실패로 다른 검증이나 확보한 결과 보고를 중단하지 않는다.
