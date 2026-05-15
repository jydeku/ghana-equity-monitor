"""
World Bank WDI + Findex API Connector
======================================
Pulls two types of financial inclusion data:

1. WDI Annual Indicators - available every year
   (mobile subscriptions, urban population, GDP, GINI)

2. Global Findex Survey Indicators - source 33, every 3 years
   (account ownership, active accounts, mobile payments)
   All disaggregated by gender, income, and age.

No API key required - completely free and open.

Author: Jerry Yao Deku
Project: Ghana Financial Inclusion Equity Monitor
"""

import os
import requests
import pandas as pd
from datetime import datetime, timezone
from dotenv import load_dotenv
from loguru import logger

# Load environment variables
load_dotenv()

BRONZE_PATH = os.getenv("BRONZE_PATH", "/mnt/data/ghana-equity-monitor/bronze")
LOGS_PATH   = os.getenv("LOGS_PATH",   "/mnt/data/ghana-equity-monitor/logs")
API_BASE    = os.getenv("WORLD_BANK_API_BASE", "https://api.worldbank.org/v2")

# Configure logger
log_file = os.path.join(LOGS_PATH, "wdi_connector_{time:YYYY-MM-DD}.log")
logger.add(log_file, rotation="1 day", retention="30 days")

# Countries
COUNTRIES = {
    "GH": "Ghana",
    "NG": "Nigeria",
    "KE": "Kenya",
    "SN": "Senegal",
    "RW": "Rwanda"
}

# WDI Annual Indicators
WDI_INDICATORS = {
    "IT.CEL.SETS.P2":    "mobile_subscriptions_per100",
    "SP.URB.TOTL.IN.ZS": "urban_population_pct",
    "NY.GDP.PCAP.CD":    "gdp_per_capita_usd",
    "SI.POV.GINI":       "gini_index"
}

# Findex Survey Indicators (source 33, every 3 years)
FINDEX_INDICATORS = {
    "account_t_d":   "account_ownership_pct",
    "account_t_d_1": "account_ownership_female_pct",
    "account_t_d_2": "account_ownership_male_pct",
    "account_t_d_3": "account_ownership_poorest40_pct",
    "account_t_d_4": "account_ownership_richest60_pct",
    "gf7_n":         "active_account_pct",
    "gf7_n_1":       "active_account_female_pct",
    "gf7_n_2":       "active_account_male_pct",
    "gf7_n_3":       "active_account_poorest40_pct",
    "gf7_n_4":       "active_account_richest60_pct",
    "gf4_n":         "mobile_payment_pct",
    "gf4_n_1":       "mobile_payment_female_pct",
    "gf4_n_2":       "mobile_payment_male_pct",
    "gf4_n_3":       "mobile_payment_poorest40_pct",
    "gf4_n_4":       "mobile_payment_richest60_pct",
    "GPFI2":         "disclosure_index",
    "GPFI3":         "dispute_resolution_index",
    "GPSS":          "atm_interoperability_index"
}


def fetch_indicator(country_code: str,
                    indicator_code: str,
                    start_year: int = 2010,
                    end_year: int = 2024,
                    source: int = None) -> list:
    """
    Fetch a single indicator for a single country.
    Optional source parameter for Findex data (source=33).
    """

    source_param = f"&source={source}" if source else ""
    url = (
        f"{API_BASE}/country/{country_code}"
        f"/indicator/{indicator_code}"
        f"?format=json"
        f"&date={start_year}:{end_year}"
        f"&per_page=100"
        f"{source_param}"
    )

    try:
        logger.info(f"  Fetching {indicator_code} for {country_code}...")
        response = requests.get(url, timeout=30)
        response.raise_for_status()

        data = response.json()

        if len(data) < 2 or data[1] is None:
            logger.warning(f"  No data for {indicator_code} / {country_code}")
            return []

        records = []
        for entry in data[1]:
            records.append({
                "country_code":   entry["country"]["id"],
                "country_name":   entry["country"]["value"],
                "indicator_code": indicator_code,
                "indicator_name": entry["indicator"]["value"],
                "year":           int(entry["date"]),
                "value":          entry["value"],
                "source":         source if source else "WDI",
                "fetched_at":     datetime.now(timezone.utc).isoformat()
            })

        non_null = sum(1 for r in records if r["value"] is not None)
        logger.success(
            f"  Got {len(records)} records "
            f"({non_null} with values) for "
            f"{country_code} / {indicator_code}"
        )
        return records

    except requests.exceptions.RequestException as e:
        logger.error(f"  Request failed for {indicator_code} / {country_code}: {e}")
        return []


def fetch_all_indicators() -> pd.DataFrame:
    """
    Fetch all WDI and Findex indicators for all countries.
    """

    all_records = []

    for country_code, country_name in COUNTRIES.items():
        logger.info(f"\n{'='*50}")
        logger.info(f"Country: {country_name} ({country_code})")
        logger.info(f"{'='*50}")

        logger.info("  [WDI Annual Indicators]")
        for indicator_code in WDI_INDICATORS.keys():
            records = fetch_indicator(
                country_code, indicator_code,
                start_year=2010, end_year=2024
            )
            all_records.extend(records)

        logger.info("  [Findex Survey Indicators - Source 33]")
        for indicator_code in FINDEX_INDICATORS.keys():
            records = fetch_indicator(
                country_code, indicator_code,
                start_year=2011, end_year=2024,
                source=33
            )
            all_records.extend(records)

    if not all_records:
        logger.error("No data fetched.")
        return pd.DataFrame()

    df = pd.DataFrame(all_records)
    logger.success(f"\nTotal records fetched: {len(df)}")
    return df


def save_to_bronze(df: pd.DataFrame) -> str:
    """
    Save raw data to Bronze layer with timestamp.
    Never overwrites - each run creates a new file.
    """

    if df.empty:
        logger.error("DataFrame empty - nothing to save.")
        return ""

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    filename  = f"wdi_findex_raw_{timestamp}.csv"
    filepath  = os.path.join(BRONZE_PATH, filename)

    df.to_csv(filepath, index=False)
    logger.success(f"Saved to Bronze: {filepath}")
    logger.info(f"File size: {os.path.getsize(filepath) / 1024:.1f} KB")
    return filepath


def preview_ghana_findings(df: pd.DataFrame):
    """
    Print research-relevant preview of Ghana findings.
    """

    logger.info("\n" + "="*60)
    logger.info("GHANA RESEARCH FINDINGS PREVIEW")
    logger.info("="*60)

    # Account ownership trend
    ownership = df[
        (df["country_name"] == "Ghana") &
        (df["indicator_code"] == "account_t_d") &
        (df["value"].notna())
    ].sort_values("year")

    if not ownership.empty:
        logger.info("\n Account Ownership (% age 15+):")
        for _, row in ownership.iterrows():
            logger.info(f"   {int(row['year'])}: {row['value']:.1f}%")

    # Gender gap
    female = df[
        (df["country_name"] == "Ghana") &
        (df["indicator_code"] == "account_t_d_1") &
        (df["value"].notna())
    ].sort_values("year")

    male = df[
        (df["country_name"] == "Ghana") &
        (df["indicator_code"] == "account_t_d_2") &
        (df["value"].notna())
    ].sort_values("year")

    if not female.empty and not male.empty:
        logger.info("\n Gender Gap (Male % - Female %):")
        for (_, f_row), (_, m_row) in zip(
            female.iterrows(), male.iterrows()
        ):
            gap = m_row["value"] - f_row["value"]
            logger.info(
                f"   {int(f_row['year'])}: "
                f"Male {m_row['value']:.1f}% | "
                f"Female {f_row['value']:.1f}% | "
                f"Gap: {gap:.1f}pp"
            )

    # Registered vs active gap
    registered = df[
        (df["country_name"] == "Ghana") &
        (df["indicator_code"] == "account_t_d") &
        (df["value"].notna())
    ].sort_values("year")

    active = df[
        (df["country_name"] == "Ghana") &
        (df["indicator_code"] == "gf7_n") &
        (df["value"].notna())
    ].sort_values("year")

    if not registered.empty and not active.empty:
        logger.info("\n Registered vs Active Account Gap:")
        logger.info(" (Gap = people with accounts who dont use them)")
        reg_dict = dict(zip(registered["year"], registered["value"]))
        act_dict = dict(zip(active["year"], active["value"]))
        for year in sorted(set(reg_dict) & set(act_dict)):
            gap = reg_dict[year] - act_dict[year]
            logger.info(
                f"   {year}: "
                f"Registered {reg_dict[year]:.1f}% | "
                f"Active {act_dict[year]:.1f}% | "
                f"Inactive gap: {gap:.1f}pp"
            )


def main():
    logger.info("="*60)
    logger.info("Ghana Financial Inclusion Equity Monitor")
    logger.info("WDI + Findex Connector - Starting")
    logger.info("="*60)

    df = fetch_all_indicators()

    if df.empty:
        logger.error("Pipeline failed - no data fetched.")
        return

    filepath = save_to_bronze(df)

    logger.info(f"\nShape: {df.shape[0]} rows x {df.shape[1]} columns")
    logger.info(f"Countries: {df['country_name'].unique().tolist()}")
    logger.info(f"Sources: {df['source'].unique().tolist()}")

    preview_ghana_findings(df)

    logger.info("\nPipeline completed successfully.")
    logger.info(f"Bronze file: {filepath}")


if __name__ == "__main__":
    main()
