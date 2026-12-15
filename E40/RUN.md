# 실행 안내 (Windows 64비트, 이 폴더만 있으면 됨)

아래 명령은 모두 PowerShell에서 **이 폴더로 이동한 뒤** 친다.

## 0. 준비 (한 번)

1. 묶음을 동기화되지 않는 로컬 폴더에 푼다. 예: `C:\e040`. 바탕 화면과 문서 폴더는 OneDrive에 묶여 있을 수 있으니 피한다.
2. Python **3.10.11 64비트**를 설치한다: python.org → Downloads → Python 3.10.11 → "Windows installer (64-bit)". 다른 3.10.x는 환경 점검에서 걸린다.
3. 가상 환경과 패키지를 설치한다. 이때만 인터넷이 필요하다.

```
cd C:\e040
py -3.10 -m venv venv
.\venv\Scripts\python.exe -m pip install --no-deps -r requirements.txt
```

## 1. 환경 점검 (약 10초)

```
.\venv\Scripts\python.exe -B run.py check
```

마지막 줄이 `RESULT: ready`면 된다. `FAIL`이 있으면 측정하지 않는다. `WARN`은 읽고 판단한다. Dropbox가 없으면 그 항목은 `PASS`다. 이 프로그램은 다른 프로그램을 끄지 않는다.

## 2. 짧은 연기 시험 (약 2분)

```
.\venv\Scripts\python.exe -B run.py smoke
```

`SMOKE RESULT: PASS, 9 of 9 conditions`가 나와야 한다. 방화벽 창이 뜨면 "취소"를 눌러도 된다(이 PC 안에서만 통신한다).

## 3. 본 측정 (1.5–2시간 예상)

시작 전: 전원 연결 · 다른 프로그램 종료 · Windows 업데이트가 대기 중이면 먼저 끝내기 · 동기화 프로그램은 직접 종료. 도는 동안 PC를 쓰지 않는다.

```
.\venv\Scripts\python.exe -B run.py main
```

- 끊겨도 된다(Ctrl+C, 재부팅). **같은 명령**을 다시 치면 남은 블록부터 이어 한다.
- 블록 사이에서 쉬려면 `out\main\STOP`이라는 빈 파일을 만든다. 이어 하기 전에 지운다.
- `STOP: regression or invariant violated`가 나오면 그대로 두고 5번으로 결과를 묶어 보낸다. 파일을 지우거나 고치지 않는다.

## 4. 재현 (라운드 1–3, 약 30–40분 예상)

```
.\venv\Scripts\python.exe -B run.py repro
```

## 5. 결과 묶기

```
.\venv\Scripts\python.exe -B run.py pack
```

이 폴더에 `e040_results_<날짜>_<시각>.zip`이 생긴다. 안에는 결과 · 로그 · 환경 기록 · sha256 목록(`results_sha256.csv`)이 있다. 환경 기록에는 이 PC의 폴더 경로와 실행 중인 프로그램 이름 일부가 들어간다. 이 zip과 화면에 나온 sha256을 함께 보낸다.
