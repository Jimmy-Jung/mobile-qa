# agent-device의 runner·캐시 복구

- Author: JunyoungJung
- Created: 2026-10-22
- Updated: 2026-12-16

## CLI 호환성

- CLI 0.21.30은 `open --foreground`, 내장 replay와 Maestro 호환 YAML을 지원한다. 0.22.4는 `open`에 초기 snapshot이 기본이고 `--foreground`는 삭제됐다. Android에서 좌표만 관찰할 때 `snapshot --observe-only`를 쓸 수 있다. 이 결과에는 조작용 ref가 없다.
- 0.22.4에서 `agent-device plugins list --json`으로 필요한 경우만 확인한다. 네이티브 .ad replay와 test는 daemon 쪽 `@agent-device/replay`, Maestro YAML은 수집·내보내기 쪽과 실행 daemon 쪽 `@agent-device/maestro`가 필요하다. 설치가 승인된 범위에서만 해당 호스트에서 `agent-device plugins add @agent-device/replay` 또는 `agent-device plugins add @agent-device/maestro`를 사용한다. 기존 세션을 인계하고 자신이 소유한 daemon만 재시작한다. 기존 프로젝트 테스트나 독립 Maestro CLI는 별도 계약을 유지한다.
- 0.22의 close는 세션이 직접 부팅한 가상 기기를 함께 종료할 수 있다. 빌린 세션은 유지하고 다른 사용자가 기기를 사용 중이면 먼저 인계한다. session/state, runner, 영상 확정과 shutdown 결과를 각각 확인한다.
- 상태 디렉터리의 상위 폴더가 다른 사용자에게 쓰기 가능하면 0.22가 거부할 수 있다. 기존 비공개 상태 경로를 유지한다. 작업 로그·빌드·캐시·녹화는 검증한 출력 경로를 사용한다. 거부되면 권한을 풀거나 다른 볼륨으로 임의 전환하지 않는다.
- 선택형 iOS 계정 입력 runner는 별도로 검증된 0.21.30 소스만 사용한다. 일반 CLI가 0.22이면 `MOBILE_QA_AGENT_DEVICE_PACKAGE`에 이미 검증한 0.21.30 패키지 루트를 지정할 수 있다. 소스 검증을 생략하거나 일반 로그인에 해당 runner를 요구하지 않는다.

근거는 [0.22 변경 내역](https://github.com/callstack/agent-device/releases/tag/v0.22.0)과 2026-12-16에 확인한 0.21.30 및 0.22.4 CLI 도움말이다. 기기 사용자 동작은 별도로 검증한다.

## iOS 화면 녹화

현재 Xcode에서 아래 도움말이 해당 명령과 옵션을 제공하는지 확인한다. 지정한 기기의 정확한 식별자와 검증한 작업 폴더 안의 새 MP4 경로를 사용한다. 계정 입력·민감정보 노출 구간은 제외한다.

```bash
xcrun devicectl device capture screen-record --help
xcrun devicectl device capture screen-record --device "$DEVICE_UDID" \
  --destination "$OUTPUT_DIR/interaction.mp4" --duration 15
```

녹화 프로세스를 별도 실행하고 시작을 확인한 뒤 지정한 세션에서 조작한다. 15초는 예시이며 장면에 맞게 지정한다. 종료 코드, 파일 확정, 실제 영상의 대상·시작·종료 장면과 가림 여부를 검사한다. 실패하면 실기기는 agent-device, Simulator는 simctl io recordVideo로 가능한 범위를 남긴다. 동일 동작을 재전송하기 전에 앱 상태와 재시도 범위를 확인한다. GIF·영상 FPS를 렌더링 성능 수치로 사용하지 않는다.

## Runner 복구

지정한 runner 캐시·서명·캡처 파일 복사 오류가 있을 때만 읽고 현재 설치 버전의 도움말과 대조한다. 공통 [복구 제한](../SKILL.md#실패와-자동-복구)과 [제어권 인계](../SKILL.md#기기-점유와-제어권-인계)는 유지한다.

- 지정한 Runner 캐시에서 `Refusing to clean AGENT_DEVICE_IOS_RUNNER_DERIVED_PATH automatically`가 나오면 진단의 캐시 불일치 필드를 먼저 확인한다. 자동 삭제 방어를 해제하지 않는다. 유효한 기존 산출물은 서명·대상 기기 프로파일을 검증하고, 설치 버전이 지원하는 `--ios-xctestrun-file`, `--ios-xctest-derived-data-path`, `--ios-xctest-env-dir`로 명시해 재사용할 수 있다. 이 옵션은 후속 snapshot·screenshot 등 Runner 명령에도 전달한다. `.xctestrun`이 `__TESTROOT__` 상대 경로를 쓰면 env overlay도 원본과 같은 `Build/Products`에 생성해 test product 경로를 유지한다. 서명 설정은 CLI가 읽는 `AGENT_DEVICE_IOS_TEAM_ID`·`AGENT_DEVICE_IOS_BUNDLE_ID`를 사용하고, 프로젝트 기본값을 바꾸기 전에 현재 버전의 도움말을 확인한다. 기존 산출물을 쓰면 bundle ID 환경변수를 실제 host/test 앱의 식별자에 맞춘다. snapshot은 되지만 screenshot 파일 복사가 `ContainerLookupErrorDomain`으로 실패하면 앱 컨테이너 식별자 불일치를 확인한다. daemon은 시작 시 환경을 보유하므로 설정 변경 후에는 해당 상태 경로의 자신이 소유한 daemon만 공식 종료 명령으로 종료하고 새 환경에서 다시 시작한다.

최초 runner 준비·새 빌드가 필요하면 별도 준비 작업으로 구분한다. 다른 작업의 daemon·runner를 중지하지 않으며 선택한 저장소의 볼륨·출력 경계 검증과 기존 캐시 보존 규칙을 유지한다.
