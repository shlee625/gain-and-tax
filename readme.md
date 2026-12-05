# 해외주식 양도소득세용 주식 거래 분석기

## 개요

이 Python 스크립트는 한국의 해외주식 거래 양도소득세 신고 자료 준비 과정을 단순화합니다. 특히 E*TRADE, 미래에셋, 키움증권에서 처리된 거래를 대상으로 하며, 다음 주요 작업을 자동화합니다.

* **데이터 처리:** E*TRADE 거래 데이터에 원화 기준 컬럼을 추가하고 CSV 파일로 저장합니다.
* **손익 계산:** 각 주식 거래의 양도차익과 양도차손을 계산합니다.
* **통합 보고서 생성:** 모든 거래와 계산된 손익을 요약한 Excel 보고서를 생성합니다. 이 보고서는 대한민국 국세청 양도소득세 신고에 바로 활용할 수 있습니다.

## 사전 준비

* **Python 3.10**
* **pandas** 라이브러리: `pip install pandas`로 설치
* **openpyxl** 라이브러리: `pip install openpyxl`로 설치
* **pathlib** 라이브러리: `pip install pathlib`로 설치
* **rich** 라이브러리: `pip install rich`로 설치
* **selenium** 라이브러리: `pip install selenium`로 설치
* **webdriver-manager** 라이브러리: `pip install webdriver-manager`로 설치

## 데이터 준비

1. **E*TRADE:**

    - [E*TRADE 웹사이트](https://us.etrade.com)에서 거래 내역(`G&L_Collapsed.xlsx`)을 다운로드합니다.

2. **기타 증권사:**

    - 각 증권사의 안내에 따라 거래 내역을 CSV 파일로 내보냅니다.
    - CSV 파일 이름에는 인식을 위해 증권사 이름이 포함되어야 합니다. 예: "kiwoon", "miraeasset"
    - 새 증권사의 CSV 정보를 추가하려면 `common/data_gen.py`에 파싱 클래스를 구현해야 합니다.

3. **메리츠증권:**

    - 메리츠증권의 양도소득 신고용 PDF를 다운로드한 뒤, 다음 명령으로 CSV 파일로 변환합니다. 출력 파일 이름에는 `meritz`가 포함되어야 합니다.

        ```bash
        python parse_meritz_pdf.py --pdf-path path/to/meritz.pdf --output-path path/to/meritz.csv
        ```

    - 메리츠증권 PDF에는 취득일자가 없으므로 `취득일자`는 양도 연도의 1월 1일로 임시 입력됩니다. 실제 날짜가 필요하면 결과 파일에서 직접 수정하세요.

4. **지원 증권사:**

    - 현재 이 스크립트는 E*TRADE(`etrade`), 키움증권(`kiwoon`), 미래에셋(`miraeasset`), 메리츠증권(`meritz`)을 지원합니다.

5. **환율:**

USD와 KRW 간 변환에는 두 가지 방법이 있습니다. (E*TRADE 거래에는 건당 6 USD 수수료 추정치가 이 환율로 `필요경비`에 더해집니다. 다른 증권사는 자체 보고한 수수료를 사용합니다.)

- **크롤링:** `--use-crawling` 옵션을 사용해 `http://www.smbs.biz/ExRate/TodayExRate.jsp`에서 과거 환율을 자동으로 가져옵니다. 크롤링 결과는 `'db/usd_krw.json'` 파일에 자동 저장됩니다.
- **수동 입력:** 크롤링이 어려운 경우 E*TRADE 데이터에 포함된 각 날짜에 해당하는 원화 환율을 `'db/usd_krw.json'` 파일에 직접 추가해야 합니다.

## 스크립트 실행

1. **E*TRADE용 원화 정보 포함 CSV 파일 생성:**

    ```bash
    python check_stock_transaction_etrade.py --file-path path/to/G&L_Collapsed.xlsx --output-path path/to/*etrade*.csv --use-crawling True
    ```

    - `path/to/G&L_Collapsed.xlsx`를 다운로드한 E*TRADE Excel 파일 경로로 바꿉니다.
    - `path/to/*etrade*.csv`를 생성할 CSV 파일의 원하는 출력 경로로 바꿉니다.
    - 원화 환율을 수동 입력하려면 `True`를 `False`로 바꿉니다.

2. **최종 손익 표 생성:**

    ```bash
    python build_final_table.py --csv-dir path/to/csv --output-path path/to/*gain_final_save.xlsx --format-path path/to/output.xlsx
    ```

    - `path/to/csv`를 모든 CSV 파일(E*TRADE, 키움증권, 미래에셋, 메리츠증권 등)이 들어 있는 디렉터리로 바꿉니다.
    - `path/to/*gain_final_save.xlsx`를 통합 손익 표의 원하는 출력 경로로 바꿉니다.
    - `path/to/output.xlsx`를 템플릿 XLSX 파일 경로로 바꿉니다.
    - `./format/2024_gain_final.xlsx`를 사용할 수 있습니다.
