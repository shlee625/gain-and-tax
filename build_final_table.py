import argparse
import json
import pandas as pd
from datetime import datetime
from pathlib import Path
from common.data_gen import create_data_gen
from rich.table import Table
from rich.console import Console


DEBUG = False

TAX_RATE = 0.20
TAX_RATE_LOCAL = 0.02
TAX_REDUCTION = 2500000

USD_COMMISSION = 6
USD_KRW_DB_PATH = Path("db/usd_krw.json")
# Internal column marking rows that need the USD commission estimate.
# Not in the format file, so the final reindex drops it from the output.
COMMISSION_FLAG_COL = "_estimate_usd_commission"


def print_gain_tax(total_gain_loss: int) -> None:
    tax_base = max(total_gain_loss - TAX_REDUCTION, 0)
    tax = round(tax_base * TAX_RATE)
    tax_local = round(tax_base * TAX_RATE_LOCAL)

    console = Console()
    table = Table()
    table.add_column("")
    table.add_column("", justify="right", width=20)
    table.show_header = False
    table.add_row("Total Gain/Loss", f"{total_gain_loss:,} KRW")
    table.add_row("Tax Base", f"{tax_base:,} KRW")
    table.add_row("[yellow]Tax Payable[/yellow]", f"[yellow]{tax:,} KRW[/yellow]")
    table.add_row(
        "[yellow]Tax Payable Local[/yellow]", f"[yellow]{tax_local:,} KRW[/yellow]"
    )
    table.add_row(
        "[yellow]Tax Payable Total[/yellow]",
        f"[yellow]{tax + tax_local:,} KRW[/yellow]",
    )

    console.print(table)


def post_process_df(df: pd.DataFrame) -> pd.DataFrame:
    with open(USD_KRW_DB_PATH) as f:
        usd_krw_rates = json.load(f)

    shares_col = "취득유형별\n양도주식 수"

    for idx, row in df.iterrows():
        # Only brokers without their own fee data get the estimate;
        # others already carry real fees in 필요경비.
        if row.get(COMMISSION_FLAG_COL, False):
            date_key = datetime.strptime(str(row["양도일자"]), "%Y-%m-%d").strftime("%m/%d/%Y")
            rate = usd_krw_rates.get(date_key)
            if rate is None:
                print(f"Warning: No exchange rate found for {date_key}, skipping commission for row {idx}")
            else:
                df.at[idx, "필요경비"] = int(row["필요경비"]) + round(USD_COMMISSION * rate)

        shares = row[shares_col]
        if pd.notna(shares) and shares > 0:
            df.at[idx, "주당양도가액"] = round(row["양도가액"] / shares)
            df.at[idx, "주당취득가액"] = round(row["취득가액"] / shares)

    return df


def extract_tax_info(csv_dir: Path, output_path: Path, format_path: Path) -> None:
    """Extracts tax information from the given CSV files in csv_dir and adds it to the given Excel file.
    Args:
        csv_dir (Path): Path to the directory containing the CSV files that will be read.
        output_path (Path): Path to the Excel file where the tax information will be added.
        format_path (Path): Path to the Excel file containing the format.
    """
    # Read Excel file
    sheet_names = pd.ExcelFile(format_path).sheet_names
    sheet = "자료" if "자료" in sheet_names else 0
    df_format = pd.read_excel(format_path, sheet_name=sheet)
    format_columns = df_format.columns.tolist()
    df_raw = df_format.copy()

    # Read CSV files
    for input_csv_path in csv_dir.glob("*.csv"):
        brokerage_firm = create_data_gen(input_csv_path)
        if brokerage_firm is not None:
            df_new = pd.DataFrame(brokerage_firm.gen_data(format_columns))
            df_new[COMMISSION_FLAG_COL] = brokerage_firm.ESTIMATE_USD_COMMISSION
            df_raw = pd.concat([df_raw, df_new], ignore_index=True)

    # Drop empty rows (columns are aligned to the format via reindex below)
    df_raw = df_raw.dropna(how="all", axis=0).reset_index(drop=True)
    if COMMISSION_FLAG_COL in df_raw.columns:
        df_raw[COMMISSION_FLAG_COL] = df_raw[COMMISSION_FLAG_COL].astype("boolean").fillna(False).astype(bool)

    # Apply post-processing: 필요경비 (6 USD commission estimate, E*TRADE only) and per-share prices
    df_raw = post_process_df(df_raw)

    # Check total gain/loss and tax
    total_gain_loss = (
        df_raw["양도가액"].sum() - df_raw["취득가액"].sum() - df_raw["필요경비"].sum()
    )
    print_gain_tax(total_gain_loss)

    # Save to Excel, preserving exact columns from format file
    df_raw = df_raw.reindex(columns=format_columns)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    df_raw.to_excel(output_path, index=False)


def parse_args():
    """Parses command-line arguments for file paths."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv-dir", type=Path, required=True)
    parser.add_argument("--output-path", type=Path, required=True)
    parser.add_argument(
        "--format-path", type=Path, default="format/2024_gain_final.xlsx"
    )
    args = parser.parse_args()

    return args


if __name__ == "__main__":
    if DEBUG:
        # In debug mode, use a specific file and year
        year = 2025
        base_dir = Path(f"{year}")
        csv_dir = base_dir
        output_path = base_dir / f"{year}_gain_final_save.xlsx"
        format_path = Path("format/2024_gain_final.xlsx")
        extract_tax_info(csv_dir, output_path, format_path)
    else:
        args = parse_args()
        extract_tax_info(args.csv_dir, args.output_path, args.format_path)
