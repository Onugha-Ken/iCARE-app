from datetime import datetime, timedelta
import pandas as pd

date_parse_errors = set()
def clean_and_format_date(val):
        if pd.isna(val):
            return pd.NaT
        try:
            # Try Excel serial
            try:
                val_float = float(val)
                if 1 < val_float < 60000:
                    base = datetime(1899, 12, 30)
                    parsed = base + timedelta(days=val_float)
                    return parsed.strftime("%Y-%m-%d")
            except ValueError:
                pass
            # Try date string formats
            if isinstance(val, str):
                val_cleaned = val.strip().replace("12:00:00 AM", "").replace("  12:00:00 AM", "")
                val_cleaned = val_cleaned.replace(".", "/").replace("-", "/")

                for fmt in ("%Y/%m/%d", "%d/%m/%Y", "%Y-%m-%d", "%m/%d/%Y", "%d/%m/%y"):
                    try:
                        parsed = datetime.strptime(val_cleaned, fmt)
                        return parsed.strftime("%Y-%m-%d")
                    except ValueError:
                        continue
            # pandas fallback
            parsed = pd.to_datetime(val, dayfirst=True, errors='coerce')
            return parsed.strftime("%Y-%m-%d") if not pd.isna(parsed) else val
        except Exception:
            date_parse_errors.add(str(val))  # Add to summary list
            return val
        
def clean_dataframe(df, log=None):        
        date_parse_errors.clear()        
        for col in df.columns:
            if 'date' in str(col).lower() or 'nextappmt' in str(col).lower() or 'biometrics_captured' in str(col).lower():
                try:
                    df[col] = df[col].apply(clean_and_format_date)
                    df[col] = pd.to_datetime(df[col], errors='coerce')
                except Exception as e:
                    log(f"⚠️ Failed to clean column {col}: {e}")
        if date_parse_errors:
            date_parse_errors.clear()
        return df