"""
Module for parsing and processing CSV test result data received from a device.

The parser extracts CSV payloads enclosed by ``#start#`` and ``#stop#``
markers, converts them into pandas DataFrames, and provides helper
functions for result storage and summary generation.
"""

import re
from io import StringIO
from pathlib import Path
from typing import List, Optional, Dict, Any
import pandas as pd

# Pattern used to identify complete CSV payloads transmitted by the device.
# Supports both LF and CRLF line endings and ignores surrounding whitespace.
CSV_BLOCK_PATTERN = r'#start#\s*(.*?)\s*#stop#'


class CSVDataParser:
    """
    Parse, validate, and persist CSV-based test result data received from a
    device.
    """

    def __init__(self, output_dir: Optional[Path] = None):
        """
        Initialize a parser instance.

        :param output_dir:
            Directory used for storing generated output files. If omitted,
            parsing remains fully in-memory.
        """
        self.output_dir = output_dir
        if output_dir:
            output_dir.mkdir(parents=True, exist_ok=True)

        # Retains successfully parsed blocks for later inspection.
        self.parsed_blocks: List[pd.DataFrame] = []

    def extract_csv_blocks(self, raw_data: str) -> List[str]:
        """
        Extract all CSV payloads contained in a device response.

        CSV content must be enclosed by the markers::

            #start#
            ...
            #stop#

        :param raw_data:
            Raw text received from the device.

        :returns:
            List of extracted CSV payloads.
        """
        matches = re.findall(CSV_BLOCK_PATTERN, raw_data, re.DOTALL)
        return [match.strip() for match in matches if match.strip()]

    def parse_csv_block(self, csv_text: str, test_successful: Optional[bool] = None) -> pd.DataFrame:
        """
        Parse and validate a single CSV payload.

        The resulting DataFrame is normalized to ensure that numeric and
        boolean measurements are represented using appropriate data types.

        :param csv_text:
            CSV payload including the header row.

        :param test_successful:
            Optional overall test status that will be attached to all rows
            of the resulting DataFrame.

        :returns:
            Parsed and validated pandas DataFrame.

        :raises ValueError:
            If the CSV structure is invalid or required measurement fields
            are missing.
        """
        try:
            df = pd.read_csv(StringIO(csv_text.strip()))

            # Ensure that all measurements required by downstream processing
            # are available before accepting the dataset.
            required_cols = {
                'algorithm', 'stage', 'run', 'time_us',
                'stack_before', 'stack_after', 'stack_used_bytes', 'stack_ok'
            }
            missing_cols = required_cols - set(df.columns)
            if missing_cols:
                raise ValueError(f"Missing required columns: {missing_cols}")

            # Convert measurement columns into numeric types to support
            # calculations and aggregations.
            numeric_cols = ['run', 'time_us', 'stack_before', 'stack_after', 'stack_used_bytes']
            for col in numeric_cols:
                df[col] = pd.to_numeric(df[col], errors='coerce')

            # Normalize boolean measurement values to a consistent format.
            df['stack_ok'] = df['stack_ok'].astype(str).str.lower() == 'true'

            if test_successful is not None:
                df["test_successful"] = bool(test_successful)

            return df

        except Exception as e:
            raise ValueError(f"Failed to parse CSV block: {str(e)}")

    def process_raw_data(self, raw_data: str, test_successful: Optional[bool] = None) -> List[pd.DataFrame]:
        """
        Extract and parse all CSV payloads contained in a device response.

        :param raw_data:
            Raw text received from the device.

        :param test_successful:
            Optional overall test status that should be attached to each
            parsed block.

        :returns:
            List of successfully parsed DataFrames.
        """
        csv_blocks = self.extract_csv_blocks(raw_data)
        dataframes = []

        for i, csv_text in enumerate(csv_blocks):
            try:
                df = self.parse_csv_block(csv_text, test_successful=test_successful)
                dataframes.append(df)
                self.parsed_blocks.append(df)
                print(f"Successfully parsed CSV block {i + 1}: {len(df)} rows")
            except ValueError as e:
                print(f"Error parsing CSV block {i + 1}: {e}")

        return dataframes

    def save_to_excel(self, dataframes: List[pd.DataFrame], filename: str = "device_results.xlsx") -> Optional[Path]:
        """
        Store parsed results in a single Excel workbook.

        Each DataFrame is written to a dedicated worksheet to preserve the
        original block separation.

        :param dataframes:
            DataFrames to export.

        :param filename:
            Name of the generated workbook.

        :returns:
            Path to the generated workbook or ``None`` if exporting is not
            available.
        """
        if not self.output_dir:
            print("Warning: output_dir not configured, cannot save results")
            return None

        output_path = self.output_dir / filename

        try:
            with pd.ExcelWriter(output_path, engine='openpyxl') as writer:
                for i, df in enumerate(dataframes):
                    sheet_name = f"Block_{i + 1}"
                    df.to_excel(writer, sheet_name=sheet_name, index=False)

            print(f"Results saved to: {output_path}")
            return output_path

        except Exception as e:
            print(f"Error saving to Excel: {e}")
            return None

    def save_individual_files(self, dataframes: List[pd.DataFrame]) -> List[Path]:
        """
        Store each parsed block in an individual CSV file.

        Filenames are derived from the algorithm name to simplify result
        identification during later analysis.

        :param dataframes:
            DataFrames to export.

        :returns:
            Paths to all successfully generated files.
        """
        if not self.output_dir:
            print("Warning: output_dir not configured, cannot save results")
            return []

        saved_paths = []

        try:
            for i, df in enumerate(dataframes):
                if df.empty:
                    continue

                # Use algorithm information from the dataset to create
                # human-readable output filenames.
                algo = df.iloc[0].get('algorithm', f'Test_{i + 1}')
                run_num = i + 1

                safe_algo = re.sub(r"[^A-Za-z0-9._-]+", "_", str(algo)).strip("._-") or f"Test_{i + 1}"

                # Filename format:
                # ALGORITHM_RUN.csv
                filename = f"{safe_algo}_{run_num}.csv"
                filepath = self.output_dir / filename

                df.to_csv(filepath, index=False)

                print(f"✓ Saved: {filename} ({len(df)} rows)")
                saved_paths.append(filepath)

        except Exception as e:
            print(f"Error saving individual files: {e}")

        return saved_paths

    def get_summary(self, dataframes: List[pd.DataFrame]) -> Dict[str, Any]:
        """
        Generate aggregate statistics across all parsed datasets.

        :param dataframes:
            DataFrames to analyze.

        :returns:
            Dictionary containing summary metrics and dataset metadata.
        """
        if not dataframes:
            return {"total_blocks": 0, "total_tests": 0}

        combined_df = pd.concat(dataframes, ignore_index=True)

        summary = {
            "total_blocks": len(dataframes),
            "total_tests": len(combined_df),
            "algorithms": combined_df['algorithm'].unique().tolist(),
            "stages": combined_df['stage'].unique().tolist(),
            "avg_time_us": combined_df['time_us'].mean(),
            "max_stack_used": combined_df['stack_used_bytes'].max(),
            "min_stack_used": combined_df['stack_used_bytes'].min(),
            "valid_measurements": combined_df['stack_ok'].sum(),
            "invalid_measurements": (~combined_df['stack_ok']).sum(),
        }

        return summary

    def print_summary(self, dataframes: List[pd.DataFrame]) -> None:
        """
        Print a human-readable overview of parsed test results.

        :param dataframes:
            DataFrames to summarize.
        """
        summary = self.get_summary(dataframes)

        print("\n" + "=" * 60)
        print("CSV DATA SUMMARY")
        print("=" * 60)
        print(f"Total blocks parsed: {summary.get('total_blocks', 0)}")
        print(f"Total tests: {summary.get('total_tests', 0)}")

        if summary.get('total_tests', 0) > 0:
            print(f"\nAlgorithms: {', '.join(summary.get('algorithms', []))}")
            print(f"Stages: {', '.join(summary.get('stages', []))}")
            print(f"Average execution time: {summary.get('avg_time_us', 0):.2f} µs")
            print(f"Max stack used: {summary.get('max_stack_used', 0)} bytes")
            print(f"Min stack used: {summary.get('min_stack_used', 0)} bytes")
            print(f"Valid measurements: {summary.get('valid_measurements', 0)}")
            print(f"Invalid measurements: {summary.get('invalid_measurements', 0)}")

        print("=" * 60 + "\n")


def parse_device_csv_data(raw_data: str, output_dir: Optional[Path] = None) -> List[pd.DataFrame]:
    """
    Convenience wrapper for one-shot CSV processing.

    :param raw_data:
        Raw text received from the device.

    :param output_dir:
        Optional directory used for storing generated output files.

    :returns:
        List of successfully parsed DataFrames.
    """
    parser = CSVDataParser(output_dir=output_dir)
    return parser.process_raw_data(raw_data)
