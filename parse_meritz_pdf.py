import re
import argparse
import pdfplumber
import pandas as pd
from pathlib import Path
from rich.table import Table
from rich.console import Console


DEBUG = False

# ISIN line columns: ②ISIN ⑤qty ⑦per-share proceeds ⑧proceeds ⑫fees(제비용)
ISIN_LINE = re.compile(
    r"^(.*?)([A-Z0-9]{12})\s+([\d,.]+)\s+([\d,]+)\s+([\d,]+)\s+([\d,]+)$"
)
DATA_LINE = re.compile(
    r"^(.*?)61\s+(\d{4}/\d{2}/\d{2})\s+([\d,]+)\s+([\d,]+)\s+([-\d,]+)$"
)
SECTION2_HEADER = "②주식종목코드 ⑤양도주식수 ⑦주당양도가액 ⑧양도가액(⑤×⑦) ⑫제비용"


def parse_pdf(pdf_path: Path) -> list[dict]:
    all_lines = []
    in_section2 = False

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            lines = [l.strip() for l in text.splitlines() if l.strip()]
            if not in_section2:
                if SECTION2_HEADER not in text:
                    continue
                in_section2 = True
                header_idx = next(i for i, l in enumerate(lines) if SECTION2_HEADER in l)
                lines = lines[header_idx + 1:]
            all_lines.extend(lines)

    if not in_section2:
        raise ValueError(
            f"Section 2 header not found in '{pdf_path}'.\n"
            f"Expected header: '{SECTION2_HEADER}'\n"
            "The PDF layout may have changed — check the section header text."
        )

    records = []
    i = 0
    while i < len(all_lines):
        m_isin = ISIN_LINE.match(all_lines[i])
        if not m_isin:
            i += 1
            continue

        isin = m_isin.group(2)
        qty = int(float(m_isin.group(3).replace(",", "")))
        sell_amount = int(m_isin.group(5).replace(",", ""))
        fees = int(m_isin.group(6).replace(",", ""))

        name_parts = []
        if m_isin.group(1).strip():
            name_parts.append(m_isin.group(1).strip())

        i += 1
        while i < len(all_lines) and not DATA_LINE.match(all_lines[i]):
            name_parts.append(all_lines[i])
            i += 1

        if i >= len(all_lines):
            break

        m_data = DATA_LINE.match(all_lines[i])
        if m_data.group(1).strip():
            name_parts.append(m_data.group(1).strip())
        sell_date = m_data.group(2).replace("/", "-")
        buy_amount = int(m_data.group(4).replace(",", ""))
        pdf_gain = int(m_data.group(5).replace(",", ""))
        i += 1

        name = "".join(name_parts)
        gain = sell_amount - buy_amount - fees
        # ⑬ in the PDF is ⑧-⑪-⑫; a mismatch means a column was misread
        if gain != pdf_gain:
            print(
                f"Warning: {isin} ({name}) {sell_date}: computed gain {gain:,} "
                f"!= PDF gain {pdf_gain:,}"
            )

        records.append({
            "ISIN": isin,
            "Name": name,
            "Qty": qty,
            "Date Sold": sell_date,
            "Total Proceeds (KRW)": sell_amount,
            "Adjusted Cost Basis (KRW)": buy_amount,
            "Fees (KRW)": fees,
            "Gain/Loss (KRW)": gain,
        })

    if not records:
        raise ValueError(
            f"No records parsed from '{pdf_path}'.\n"
            "Section 2 header was found but no transactions matched.\n"
            "The column order or stock type code (currently '61') may have changed."
        )

    return records


def print_summary(records: list[dict]) -> None:
    total_proceeds = sum(r["Total Proceeds (KRW)"] for r in records)
    total_cost = sum(r["Adjusted Cost Basis (KRW)"] for r in records)
    total_fees = sum(r["Fees (KRW)"] for r in records)
    total_gain = sum(r["Gain/Loss (KRW)"] for r in records)

    console = Console()
    table = Table(title="Meritz")
    table.add_column("", style="bold")
    table.add_column("KRW", justify="right", width=20)
    table.add_row("Total Proceeds", f"{total_proceeds:,}")
    table.add_row("Total Cost Basis", f"{total_cost:,}")
    table.add_row("Total Fees", f"{total_fees:,}")
    color = "green" if total_gain >= 0 else "red"
    table.add_row("Total Gain/Loss", f"[{color}]{total_gain:,}[/{color}]")
    table.add_row("Transactions", str(len(records)))
    console.print(table)


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf-path", type=Path, required=True,
                        help="Path to the Meritz PDF file")
    parser.add_argument("--output-path", type=Path, required=True,
                        help="Path to the output CSV file (include 'meritz' in the name)")
    return parser.parse_args()


if __name__ == "__main__":
    if DEBUG:
        year = 2025
        pdf_path = Path(f"{year}/meritz.pdf")
        output_path = Path(f"{year}/meritz.csv")
    else:
        args = parse_args()
        pdf_path = args.pdf_path
        output_path = args.output_path

    records = parse_pdf(pdf_path)
    print_summary(records)

    df = pd.DataFrame(records)
    df.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(f"Saved {len(records)} records to {output_path}")
