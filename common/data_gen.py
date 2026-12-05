import pandas as pd
from pathlib import Path
from datetime import datetime


def create_data_gen(file_path: Path) -> None:
    if "kiwoom" in file_path.stem:
        return DataGenKiwoom(file_path)
    elif "etrade" in file_path.stem:
        return DataGenETrade(file_path)
    elif "miraeasset" in file_path.stem:
        return DataGenMiraeAsset(file_path)
    elif "meritz" in file_path.stem:
        return DataGenMeritz(file_path)
    else:
        print(f"Unknown firm type: {file_path.stem}")
        return None


def convert_to_amount(amount: str | int) -> int:
    if isinstance(amount, str):
        return int(amount.replace(",", "").strip())
    elif isinstance(amount, int):
        return amount
    elif isinstance(amount, float):
        return int(amount)
    else:
        raise ValueError("Invalid amount type")


ISIN_COL_CANDIDATES = [
    "국제증권식별번호\n(ISIN코드, 종목코드)",
    "국제증권식별번호\n(ISIN코드)",
]


def _find_isin_col(format_columns: list[str]) -> str:
    for candidate in ISIN_COL_CANDIDATES:
        if candidate in format_columns:
            return candidate
    return ISIN_COL_CANDIDATES[-1]


class DataGen:
    # True only for brokers whose export has no fee data: build_final_table
    # then adds a flat USD commission estimate to 필요경비 for their rows.
    # Brokers that report their own fees must leave this False to avoid
    # double counting.
    ESTIMATE_USD_COMMISSION = False

    def __init__(self, filepath: Path) -> None:
        self.filepath = filepath

    def _get_basic_info(self, isin_col: str):
        info_basic = {
            "주식 종목명": None,
            "국내/국외 구분": "2",
            "취득유형별\n양도주식 수": None,  # int
            "세율구분": "61",
            "주식등 종류": "61",
            "양도물건 종류": "10",
            "취득유형": "01",
            "양도일자": None,  # 날짜 2023-06-19
            "양도가액": None,  # int
            "취득일자": None,  # 날짜 2023-06-19
            "취득가액": None,  # int
            "필요경비": None,  # int
            isin_col: None,  # str
            "국외자산국가코드": "US",
            "국외자산내용": "증권",
        }
        return info_basic


class DataGenETrade(DataGen):
    ESTIMATE_USD_COMMISSION = True  # E*TRADE G&L export has no fee column

    def __init__(self, filepath: Path) -> None:
        super().__init__(filepath)
        self.df = pd.read_csv(filepath)

    def gen_data(self, format_columns: list[str]):
        isin_col = _find_isin_col(format_columns)
        output_list = []
        for _, row in self.df.iterrows():
            info_basic = self._get_basic_info(isin_col)
            info_basic["주식 종목명"] = row["Symbol"]
            info_basic["취득유형별\n양도주식 수"] = convert_to_amount(row["Qty."])
            info_basic["양도일자"] = datetime.strptime(
                row["Date Sold"], "%m/%d/%Y"
            ).strftime("%Y-%m-%d")
            info_basic["양도가액"] = convert_to_amount(row["Total Proceeds (KRW)"])
            info_basic["취득일자"] = datetime.strptime(
                row["Date Acquired"], "%m/%d/%Y"
            ).strftime("%Y-%m-%d")
            info_basic["취득가액"] = convert_to_amount(row["Adjusted Cost Basis (KRW)"])
            info_basic["필요경비"] = 0
            info_basic[isin_col] = "US7475251036"
            output_list.append(info_basic)
        return output_list


class DataGenKiwoom(DataGen):
    def __init__(self, filepath: Path) -> None:
        super().__init__(filepath)

        for enc in ("utf-8-sig", "euc-kr"):
            try:
                df = pd.read_csv(filepath, encoding=enc, skiprows=1)
                if "종목코드" in df.columns:
                    # Old single-row format: each row is one complete transaction
                    self.df = df
                    self.new_format = False
                else:
                    # New paired-row format (2025+): first row is sub-header, skip it
                    self.df = df.iloc[1:].reset_index(drop=True)
                    self.new_format = True
                break
            except UnicodeDecodeError:
                continue

    def gen_data(self, format_columns: list[str]):
        isin_col = _find_isin_col(format_columns)
        if self.new_format:
            return self._gen_data_new(isin_col)
        return self._gen_data_old(isin_col)

    def _gen_data_old(self, isin_col: str):
        output_list = []
        for _, row in self.df.iterrows():
            info_basic = self._get_basic_info(isin_col)
            info_basic["주식 종목명"] = row["종목명"]
            info_basic["취득유형별\n양도주식 수"] = convert_to_amount(row["매도수량"])
            info_basic["양도일자"] = row["매도일"].replace("/", "-")
            info_basic["양도가액"] = convert_to_amount(row["매도금액"])
            info_basic["취득일자"] = row["매수일"].replace("/", "-")
            info_basic["취득가액"] = convert_to_amount(row["매수금액"])
            info_basic["필요경비"] = convert_to_amount(row["필요경비"])
            info_basic[isin_col] = row["종목코드"]
            output_list.append(info_basic)
        return output_list

    def _gen_data_new(self, isin_col: str):
        # 2025+ format: pairs of rows per transaction
        # Sell row: 종목명=name, 매도수량, 매도일=sell_date, 매도금액=sell_amount
        # Buy row:  종목명=ISIN, 매도일=buy_date, 매도금액=buy_amount (columns reused)
        output_list = []
        df = self.df
        i = 0
        while i < len(df):
            sell_row = df.iloc[i]
            if pd.isna(sell_row["매도수량"]):
                i += 1
                continue
            buy_row = df.iloc[i + 1] if i + 1 < len(df) else None
            info_basic = self._get_basic_info(isin_col)
            info_basic["주식 종목명"] = sell_row["종목명"]
            info_basic["취득유형별\n양도주식 수"] = convert_to_amount(sell_row["매도수량"])
            info_basic["양도일자"] = sell_row["매도일"].replace(".", "-")
            info_basic["양도가액"] = convert_to_amount(sell_row["매도금액"])
            if buy_row is not None:
                info_basic["취득일자"] = buy_row["매도일"].replace(".", "-")
                info_basic["취득가액"] = convert_to_amount(buy_row["매도금액"])
                info_basic[isin_col] = buy_row["종목명"]
            # 필요경비 lives on the sell row (empty on the buy row)
            fees = sell_row["필요경비"]
            info_basic["필요경비"] = 0 if pd.isna(fees) else convert_to_amount(fees)
            output_list.append(info_basic)
            i += 2
        return output_list


class DataGenMiraeAsset(DataGen):
    def __init__(self, filepath: Path) -> None:
        super().__init__(filepath)
        df = pd.read_csv(filepath, encoding="euc-kr")
        self.df = df.dropna(axis=0, how="any")

    def gen_data(self, format_columns: list[str]):
        isin_col = _find_isin_col(format_columns)
        output_list = []
        for _, row in self.df.iterrows():
            info_basic = self._get_basic_info(isin_col)
            info_basic["주식 종목명"] = row["종목명"]
            info_basic["취득유형별\n양도주식 수"] = convert_to_amount(row["양도주식수"])
            info_basic["양도일자"] = row["양도일자"]
            info_basic["양도가액"] = convert_to_amount(row["양도가액(원)"])
            info_basic["취득일자"] = row["취득일자"]
            info_basic["취득가액"] = convert_to_amount(row["취득가액(원)"])
            info_basic["필요경비"] = convert_to_amount(row["필요경비(원)"])
            info_basic[isin_col] = row["표준종목번호"]
            output_list.append(info_basic)
        return output_list


class DataGenMeritz(DataGen):
    def __init__(self, filepath: Path) -> None:
        super().__init__(filepath)
        self.df = pd.read_csv(filepath)
        self.has_fees = "Fees (KRW)" in self.df.columns
        if not self.has_fees:
            print(
                f"Warning: '{filepath}' has no 'Fees (KRW)' column; 필요경비 set to 0. "
                "Re-run parse_meritz_pdf.py to include fees."
            )

    def gen_data(self, format_columns: list[str]):
        isin_col = _find_isin_col(format_columns)
        output_list = []
        for _, row in self.df.iterrows():
            info_basic = self._get_basic_info(isin_col)
            info_basic["주식 종목명"] = row["Name"]
            info_basic["취득유형별\n양도주식 수"] = int(row["Qty"])
            info_basic["양도일자"] = row["Date Sold"]
            info_basic["양도가액"] = int(row["Total Proceeds (KRW)"])
            # PLACEHOLDER: the Meritz statement has no acquisition date (only an
            # average per-share cost), so Jan 1 of the sell year is used.
            # Correct it by hand in the output if the real date is needed.
            info_basic["취득일자"] = row["Date Sold"][:4] + "-01-01"
            info_basic["취득가액"] = int(row["Adjusted Cost Basis (KRW)"])
            info_basic["필요경비"] = int(row["Fees (KRW)"]) if self.has_fees else 0
            info_basic[isin_col] = row["ISIN"]
            output_list.append(info_basic)
        return output_list
