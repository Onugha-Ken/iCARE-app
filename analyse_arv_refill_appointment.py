import os, sys, re
from datetime import datetime, timedelta, date
import pandas as pd
import numpy as np
import time
import traceback
import calendar
from pathlib import Path
from bokeh.resources import CDN
from bokeh.plotting import figure
from bokeh.models import ColumnDataSource, LabelSet, HoverTool #, FuncTickFormatter
from bokeh.embed import file_html
from bokeh.resources import CDN
from bokeh.io.export import export_png
from pptx import Presentation
from pptx.util import Inches
from openpyxl import Workbook
from openpyxl.drawing.image import Image as ExcelImage
from collections import OrderedDict
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

def run_analysis_worker(eligible_file, current_file, merged_refills_list, qtr_end, export_groupings, 
                            base_export_dir, formatted_date:date, thread=None):       
        if merged_refills_list is None:
            merged_refills_list = pd.DataFrame() 
        def log(msg):
            if thread:
                thread.log.emit(msg)
            else:
                print(msg)

        def progress(val):
            if thread:
                thread.progress.emit(val)

        try:
            progress(40)
            start_time = time.time()
            arv_eligible = eligible_file.copy()
            
            # Display the latest dates from ARV eligible data        
            cols = ['LastPickupDate', 'NextAppmt']
            # Coerce to datetime
            for col in cols:
                arv_eligible[col] = pd.to_datetime(arv_eligible[col], errors='coerce')

            max_values = arv_eligible[cols].max()
            log("Most recent dates from ARV eligible refill data:")
            log(max_values.to_string())

            cscc_codes = ['BODWX46tM9Y', 'BPvnX1MlAAl', 'elrdVlVn0kp', 'gkOIcMHnyHM', 'Ho8HeGPzmwk', 'ki7kLIEcJ0r', 
                          'MruZ0YOqYQV', 'qEW4Bhjh7Lv', 'R8c34xK5kp3', 'wblyUihZxEk']
            # Assign 'cscc' to 'FacType' where 'DATIMCode' is in cscc_codes
            arv_eligible['FacType'] = arv_eligible['DATIMCode'].apply(lambda x: 'CSCC' if x in cscc_codes else 'GP')

            # Format month-year string for each appointment
            # Get the month for each appointment
            arv_eligible['AppmtMonthYear'] = arv_eligible['NextAppmt'].dt.strftime('%b %Y')
            # Get the week for each appointment
            def get_week_label(date):
                """Return a clean week label like 'Oct 2024 - WK 1' based on the date."""
                if pd.isna(date):
                    return ""  # Skip if date is missing                
                first_day = date.replace(day=1)
                weekday = first_day.weekday()                
                # Align the first week to start on Monday
                week_starts = [first_day + timedelta(days=i*7 - weekday) for i in range(5)]
                
                for i, start in enumerate(week_starts):
                    end = start + timedelta(days=6)
                    if start <= date <= end:
                        return f"{date.strftime('%b %Y')} - WK {i+1}"                
                return f"{date.strftime('%b %Y')} - WK 5"  # Fallback
            
            arv_eligible['AppmtMonthYearWeek'] = arv_eligible['NextAppmt'].apply(get_week_label)

            # Define AgeGroup
            bins = [-0.001,15,25,50,140] 
            labels = ['0-14', '15-24', '25-49', '50+'] 
            arv_eligible['AgeGroup'] = pd.cut(arv_eligible['CurrentAge'], bins=bins, labels=labels, right=False)
            
            # Analyze ARV Eligible Clients' Current refill status
            current_list = current_file.copy()
            current_list2 = current_list.filter(
                ['Pepid_datim','LastPickupDate','NextAppmt','DaysOfARVRefill','CurrentARTStatus_28Days',
                'Reason_for_Termination','Date_of_Termination'])            
            # Coerce latest dates to datetime
            for col in cols:
                current_list2[col] = pd.to_datetime(current_list2[col], errors='coerce')

            max_values2 = current_list2[cols].max()
            log("Most recent dates from current quarter line list:")
            log(max_values2.to_string())
		
            current_list2.rename(
                columns = {'LastPickupDate':'LatestPickupDate', 'NextAppmt':'LatestAppmt','DaysOfARVRefill':'LatestARVRefill',
                         'CurrentARTStatus_28Days':'LatestARTStatus','Date_of_Termination':'Latest_Date_of_Termination', 
                        'Reason_for_Termination':'Latest_Reason_for_Termination'}, inplace = True)

            # MATCH CURRENT REFILLS
            merged_current_refills = pd.merge(arv_eligible, current_list2, on='Pepid_datim', how='left')

            merged_current_refills.loc[merged_current_refills['SurgeCommand'] == 'Amkpa', 'SurgeCommand'] = 'Ankpa'

            merged_current_refills['LatestPickupDate'] = pd.to_datetime(merged_current_refills['LatestPickupDate']).dt.date
            merged_current_refills['LatestAppmt'] = pd.to_datetime(merged_current_refills['LatestAppmt']).dt.date
            merged_current_refills['LastPickupDate'] = pd.to_datetime(merged_current_refills['LastPickupDate']).dt.date
            merged_current_refills['NextAppmt'] = pd.to_datetime(merged_current_refills['NextAppmt']).dt.date
            
            cond_refill = (merged_current_refills['LatestPickupDate'] > merged_current_refills['LastPickupDate']) 
            merged_current_refills['RecentPickup'] = np.where(cond_refill, 'Yes', '')

            eligible_refill = (merged_current_refills['Pepid_datim'] !='') 
            merged_current_refills['EligibleRefills'] = np.where(eligible_refill, 'Yes', '')
            
            # Drop missing appointments
            merged_refills_list = merged_current_refills[~merged_current_refills['NextAppmt'].isna()].copy()     

            def parse_week_label(week_label):
                """Convert 'Jul 2025 - WK 2' to (start_date, end_date)."""
                try:
                    parts = week_label.split(" - ")
                    if len(parts) != 2:
                        return None, None
                    month_str, year_str = parts[0].split()
                    week_num = int(parts[1].replace("WK", "").strip())
                    month = datetime.strptime(month_str, "%b").month
                    year = int(year_str)
                    first_day = datetime(year, month, 1)
                    weekday = first_day.weekday()  # Monday=0
                    week_start = first_day + timedelta(days=(week_num - 1)*7 - weekday)
                    week_end = week_start + timedelta(days=6)
                    return week_start.date(), week_end.date()
                except Exception:
                    return None, None   

            def classify_refill(row):
                """
                Classify refill timing relative to the scheduled appointment date.                
                Categories:
                    - Same Day Refill: pickup == appointment date
                    - Frontload: pickup before appointment date
                    - Defaulter: pickup within 7 days after appointment date
                    - Not Timely: pickup > 7 days after appointment date or missing data
                Also returns 'Timely Appointment' flag (1 for timely, 0 otherwise).
                """
                pickup = row['LatestPickupDate']
                new_appt = row['LatestAppmt']
                last_pickup = row['LastPickupDate']
                appt = row['NextAppmt']
                label = row['AppmtMonthYear']      

                appt_week = row['AppmtMonthYearWeek']

                wk_start, wk_end = parse_week_label(appt_week)
                pickup_week_label = get_week_label(pickup)

                # Handle missing or invalid dates
                if pd.isna(pickup) or pd.isna(last_pickup) or pd.isna(new_appt) or pickup <= last_pickup or appt == new_appt:
                    return f'Not Refilled {label}'
                # Calculate day difference
                delta_days = (pickup - appt).days
                # Classify based on timing
                if delta_days == 0:
                    return f'Same Day Refill {label}'
                elif delta_days < 0:
                    return f'Frontload {label}'
                elif 0 < delta_days < 7:
                    return f'Defaulter {label}'                      
                # Else: figure out how late and include pickup month  
                months_diff = (pickup.year - appt.year) * 12 + (pickup.month - appt.month)
                pickup_label = pickup.strftime('%b %Y')
                # Same-month but ≥7 days late
                if (pickup_label == label) and (delta_days >= 7):
                    return f'Refilled ≥7 Days After Appt'
                # Existing cross-month logic
                elif months_diff == 1 or months_diff == 2:
                    return f'Refilled {pickup_label}'
                # Default (other or much later)
                else:
                    return f'Refilled {pickup_label}'
                       
            # Apply
            merged_refills_list['RefillTiming'] = merged_current_refills.apply(classify_refill, axis=1)

            # Create Boolean flags
            merged_refills_list['IsTimely'] = (
                merged_refills_list['RefillTiming'].str.contains("Same Day Refill|Frontload|Defaulter")
            )

            merged_refills_list['IsNotTimely'] = ~merged_refills_list['RefillTiming'].astype(str).str.contains(
                "Same Day Refill|Frontload", na=False
            )


            # Calculate Latest_ExpectedPickupDate for Refilled but TX_ML
            merged_refills_list['Latest_ExpectedPickupDate'] = pd.to_datetime(merged_refills_list['LatestAppmt'], errors='coerce').dt.date + np.timedelta64(28, 'D')
            
            merged_refills_list['IsNotRefilled'] = merged_refills_list['RefillTiming'].str.startswith("Not Refilled")

            # --- Safe RefilledLater classification ---
            if 'RefillTiming' in merged_refills_list.columns:
                refill_str = merged_refills_list['RefillTiming'].astype(str)
            else:
                refill_str = pd.Series([''] * len(merged_refills_list))

            # Ensure we’re working on valid string-based Series
            cond_refill_later = (
                refill_str.str.contains("Refilled", na=False) &
                (~refill_str.str.startswith("Not Refilled", na=False))
            )
            # Assign safely
            merged_refills_list['RefilledLater'] = np.select(
                [cond_refill_later],
                [refill_str],
                default=''
            ) 
            merged_refills_list['OtherRefills'] = np.where(
                merged_refills_list['IsTimely'] == False,
                merged_refills_list['RefillTiming'],
                ''
            )

            merged_refills_list['Initial_ExpectedRefillDate'] = pd.to_datetime(merged_refills_list['NextAppmt'], errors='coerce').dt.date + np.timedelta64(28, 'D')
            merged_refills_list['Initial_ExpectedRefillDate'] = pd.to_datetime(merged_refills_list['Initial_ExpectedRefillDate'], errors='coerce')           
        
            # Create RefilledButTX_ML column 
            def classify_tx_ml(row, qtr_end):
                # Get IsTimely as a boolean; default to False if missing
                is_timely = bool(row.get('IsTimely', False))

                if (
                    is_timely and
                    pd.notna(row.get('Latest_ExpectedPickupDate')) and
                    row['Latest_ExpectedPickupDate'] <= qtr_end
                ):
                    return f"Refilled {row.get('AppmtMonthYear', '')} But TX_ML"

                return ''

            # Apply with lambda to allow access to qtr_end
            merged_refills_list['RefilledButTX_ML'] = merged_refills_list.apply(lambda row: classify_tx_ml(row, qtr_end), axis=1)

            merged_refills_list['IsTXML'] = merged_refills_list['RefilledButTX_ML'] != ''

            def classify_tx_ml_outcome(row):
                if row['RefilledButTX_ML'] == '':
                    return ''  # Not tagged for TX_ML
                # Definite TX_ML outcome (not Active/In-Active)
                if row['LatestARTStatus'] not in ['Active', 'In-Active']:
                    return row['LatestARTStatus']
                # Otherwise, treat as Inactive (default fallback for clients with recent refill but no status change)
                return 'Inactive'

            merged_refills_list['TX_ML Outcome'] = merged_refills_list.apply(classify_tx_ml_outcome, axis=1)

            def get_tx_ml_week_label(row):
                if pd.isna(row['Latest_ExpectedPickupDate']) or row['TX_ML Outcome'] != 'Inactive':
                    return ''
                # Extract the week number and month abbreviation
                date = pd.to_datetime(row['Latest_ExpectedPickupDate'])
                week_num = (date.day - 1) // 7 + 1
                month_abbr = calendar.month_abbr[date.month]  # e.g., "Dec"
                return f"Inactive {month_abbr} WK {week_num}"
            # Apply
            merged_refills_list['TX_ML Outcome Week'] = merged_refills_list.apply(get_tx_ml_week_label, axis=1)         
            
            def classify_expected_status(row):
                if row['IsTimely'] is True:
                    return ''
                
                status = row['LatestARTStatus']
                
                if status == 'Dead':
                    return 'Dead'
                elif status == 'Stopped':
                    return 'Stopped'
                elif status == 'Transferred Out':
                    return 'Transferred Out'
                elif status == 'In-Active':
                    if pd.notna(row['Initial_ExpectedRefillDate']) and pd.notna(row['NextAppmt']):
                        # Get week number in NextAppmt month
                        year = row['NextAppmt'].year
                        month = row['NextAppmt'].month
                        last_day = calendar.monthrange(year, month)[1]
                        last_date_of_month = pd.Timestamp(year, month, last_day)

                        if row['Initial_ExpectedRefillDate'] <= last_date_of_month:
                            day = row['Initial_ExpectedRefillDate'].day
                            week = (day - 1) // 7 + 1
                            label_month = row['NextAppmt'].strftime('%b %Y')
                            return f"IIT {label_month} WK {week}"
                # Fallback: Use OtherRefills for any Active or unclassified row
                if status == 'Active' or pd.notna(row['OtherRefills']):
                    return row['OtherRefills']
                return ''

            # Apply        
            merged_refills_list['MissedApptStatus'] = merged_refills_list.apply(classify_expected_status, axis=1)                        
                
            def classify_refill_week(row):
                # label = row['AppmtMonthYear']
                appt = row['NextAppmt']
                pickup = row['LatestPickupDate']
                last_pickup = row['LastPickupDate']
                new_appt = row['LatestAppmt']
                appt_week = row['AppmtMonthYearWeek']

                wk_start, wk_end = parse_week_label(appt_week)
                pickup_week_label = get_week_label(pickup)
                appt_week_label = get_week_label(appt)

                # If invalid/missing data
                if pd.isna(pickup) or pd.isna(last_pickup) or pd.isna(new_appt) or pd.isna(appt) or appt == new_appt:
                    return f'Not Refilled {get_week_label(appt)}'
                
                # Calculate day difference
                delta_days = (pickup - appt).days
                # Classify based on timing
                if delta_days == 0:
                    return f'Same Day Refill {get_week_label(appt)}'
                elif delta_days < 0:
                    return f'Frontload {get_week_label(appt)}'
                elif 0 < delta_days < 7:
                    return f'Defaulter {get_week_label(appt)}'                
                # # --- Identify Unbookeds (Booked before current week, refilled within week) ---
                # if (
                #     pd.notna(pickup)
                #     and pd.notna(appt)
                #     and appt < wk_start                      # appointment booked before current week
                #     and wk_start <= pickup <= wk_end         # refill occurred within this week
                # ):
                #     return f'Unbooked {pickup_week_label} (Refilled)'                
                # Else: figure out how late and include pickup month  
                months_diff = (pickup.year - appt.year) * 12 + (pickup.month - appt.month)
               
                if (pickup_week_label == appt_week_label) and (delta_days >= 7):
                    return f'Refilled {pickup_week_label} ≥7 Days After Appt'
                # Existing cross-month logic
                elif months_diff == 1 or months_diff == 2:
                    return f'Refilled {pickup_week_label}'
                # Default (other or much later)
                else:
                    return f'Refilled {pickup_week_label}'
            # Apply
            merged_refills_list['RefillWeek'] = merged_refills_list.apply(classify_refill_week, axis=1)

            # Create weekly flags 
            # Timely (Boolean)
            merged_refills_list['IsTimelyWeek'] = (
                merged_refills_list['RefillWeek'].str.contains(
                    "Same Day Refill|Frontload|Defaulter", 
                    na=False)
            )
            # Not Timely (Boolean)
            merged_refills_list['IsNotTimelyWeek'] = (
                ~merged_refills_list['RefillWeek'].str.contains(
                    "Same Day Refill|Frontload",
                    na=False)
            )

            merged_refills_list['IsNotRefilledWeek'] = (merged_refills_list['RefillWeek'].astype(str).str.startswith("Not Refilled"))

            #--- Safe Refilledlater_week classification ---
            if 'RefillWeek' in merged_refills_list.columns:
                refill_str = merged_refills_list['RefillWeek'].astype(str)
            else:
                refill_str = pd.Series([''] * len(merged_refills_list))

            # Ensure valid string-based Series
            cond_refill_later_week = (
                refill_str.str.contains("Refilled", na=False) &
                (~refill_str.str.startswith("Not Refilled", na=False))
            )

            # Assign safely
            merged_refills_list['RefilledLaterWeek'] = np.select([cond_refill_later_week], [refill_str], default='')

            thread.progress.emit(100)
            elapsed = (time.time() - start_time)
            log(f"Processing completed in {elapsed:.2f} seconds") 

            def summarize_appointments_monthly(source_df, groupings, time_level='monthly'):
                """
                Summarize refill behaviors and performance metrics by groupings and time level.
                Returns a DataFrame and list of refill-related columns.
                """
                df = source_df.copy()

                # Ensure expected columns exist
                expected_cols = [
                    'EligibleRefills', 'RefillTiming', 'IsTimely',
                    'IsNotTimely', 'MissedApptStatus', 'RefilledLater', 'RefilledLaterWeek'
                ]
                for col in expected_cols:
                    if col not in df.columns:
                        df[col] = None

                # Choose correct time column based on level
                time_col = 'AppmtMonthYear' if time_level == 'monthly' else 'AppmtMonthYearWeek'
                if time_col not in df.columns:
                    raise KeyError(f"❌ Expected time column '{time_col}' not found in DataFrame")

                # Build grouping columns
                group_cols = [g for g in groupings if g in df.columns]
                group_cols.append(time_col)

                summaries = []
                refill_later_cols = set()

                for keys, group in df.groupby(group_cols):
                    if isinstance(keys, (list, tuple)):
                        row_dict = {col: val for col, val in zip(group_cols, keys)}
                    else:
                        row_dict = {group_cols[0]: keys}

                    eligible = group[group['EligibleRefills'] == 'Yes']
                    total_booked = len(eligible)

                    def match_col(pattern):
                        return eligible['RefillTiming'].str.contains(pattern, na=False)

                    frontload = eligible[match_col("Frontload")]
                    same_day = eligible[match_col("Same Day Refill")]
                    defaulter = eligible[match_col("Defaulter")]
                    late_refills = eligible[match_col("≥7 Days After Appt")]                    

                    timely = eligible[eligible['IsTimely'] == True]
                    missed = eligible[eligible['IsNotTimely'] == True]

                    total_refills = len(frontload) + len(same_day) + len(defaulter) + len(late_refills)

                    pre_appointment_rate = round((len(frontload) / total_booked), 3) if total_booked > 0 else 0.0
                    timely_rate = round((len(timely) / total_booked), 3) if total_booked > 0 else 0.0
                    total_refill_rate = round((total_refills / total_booked), 3) if total_booked > 0 else 0.0

                    summary = OrderedDict()
                    summary.update(row_dict)
                    summary["Booked Appointments"] = total_booked
                    summary["Front-loaded"] = len(frontload)
                    summary["Same Day Refill"] = len(same_day)
                    summary["Defaulter"] = len(defaulter)
                    summary["Booked & Refilled ≥7 Days After Appt"] = len(late_refills)
                    summary["Timely Pick Up"] = len(timely)
                    summary["Missed Appointment"] = len(missed)
                    summary["Total Refills"] = total_refills
                    summary["Pre-Appointment Pick-Up Rate (%)"] = pre_appointment_rate
                    summary["% Timely Pick Up"] = timely_rate
                    summary["Total Refill Rate (%)"] = total_refill_rate

                    # --- Handle RefilledLater columns dynamically ---
                    refill_col = 'RefilledLaterWeek' if time_level == 'weekly' else 'RefilledLater'
                    refill_data = eligible[eligible[refill_col].notna() & (eligible[refill_col].astype(str).str.strip() != "")]
                    refill_counts = refill_data[refill_col].value_counts().to_dict()
                    for refill_cat, count in refill_counts.items():
                        summary[f"{refill_col}: {refill_cat}"] = count
                        refill_later_cols.add(f"{refill_col}: {refill_cat}")

                    summaries.append(summary)

                df_summary = pd.DataFrame(summaries)
                numeric_cols = df_summary.select_dtypes(include=[np.number]).columns
                df_summary[numeric_cols] = df_summary[numeric_cols].fillna(0)

                df_summary["TimeLevel"] = time_level
                df_summary.attrs["refilled_later_cols"] = list(refill_later_cols)

                return df_summary, list(refill_later_cols)
          
            def generate_ip_state_fac_pivot(merged_refills_list, groupings):
                cscc_current_refills = merged_refills_list[merged_refills_list.FacType == 'CSCC']
                gp_current_refills = merged_refills_list[merged_refills_list.FacType == 'GP']

                all_results = []
                refilled_later_cols_map = {}

                # --- AGE-BASED REFILL AGGREGATION ---
                for time_level in ['monthly', 'weekly']:
                    if 'FacType' in groupings:
                        for source_df, fac_label in [(cscc_current_refills, 'CSCC'), (gp_current_refills, 'GP')]:
                            result_df = _run_age_refill_agg(source_df, groupings, time_level)
                            result_df['FacType'] = fac_label
                            result_df['TimeLevel'] = time_level
                            result_df['SummaryType'] = 'AgeBased'
                            refilled_later_cols_map[(fac_label, time_level)] = result_df.attrs.get('refilled_later_cols', [])
                            all_results.append(result_df)
                    else:
                        result_df = _run_age_refill_agg(merged_refills_list, groupings, time_level)
                        result_df['TimeLevel'] = time_level
                        result_df['FacType'] = 'All'
                        result_df['SummaryType'] = 'AgeBased'
                        refilled_later_cols_map[('All', time_level)] = result_df.attrs.get('refilled_later_cols', [])
                        all_results.append(result_df)

                # --- NON-AGEGROUP SUMMARIES (Monthly + Weekly) ---
                non_age_groupings = [g for g in groupings if g != 'AgeGroup']

                for time_level in ['monthly', 'weekly']:
                    df_summary, refill_cols_lookup_2 = summarize_appointments_monthly(merged_refills_list, non_age_groupings, time_level)
                    df_summary['SummaryType'] = f'{time_level.capitalize()}_Compliance'
                    all_results.append(df_summary)
                    refilled_later_cols_map[f'{time_level.capitalize()}_Compliance'] = refill_cols_lookup_2 # Merge column lookup maps
                # Merge outputs
                combined = pd.concat(all_results, ignore_index=True)
                return combined, refilled_later_cols_map              

            def _run_age_refill_agg(source_df, groupings, time_level):
                group_cols = ['AgeGroup']
                if 'IP' in groupings:
                    group_cols.insert(0, 'IP')
                if 'State' in groupings:
                    group_cols.insert(0, 'State')
                if 'SurgeCommand' in groupings:
                    group_cols.insert(0, 'SurgeCommand')
                if 'LGA' in groupings:
                    group_cols.insert(0, 'LGA')
                if 'FacilityName' in groupings:
                    group_cols.insert(0, 'FacilityName')
                # Default fallback to IP
                if not group_cols:
                    group_cols.insert(0, 'IP')

                time_col = 'AppmtMonthYearWeek' if time_level == 'weekly' else 'AppmtMonthYear'
                group_cols.append(time_col)

                # --- Create the aggregated dataframe depending on time_level ---
                if time_level == 'weekly':
                    agg_df = source_df.groupby(group_cols).agg(
                        EligibleWeeklyRefills=('Pepid_datim', 'count'),
                        WeeklyTimelyRefills=('IsTimelyWeek', 'sum'),   # use sum if IsTimelyWeek is flag-like
                        NotRefilledWeekly=('IsNotRefilledWeek', 'sum'),
                    ).reset_index()
                else:
                    agg_df = source_df.groupby(group_cols).agg(
                        EligibleRefills=('Pepid_datim', 'count'),
                        TimelyRefill=('IsTimely', 'sum'),              # sum of flag column
                        RefilledButTX_ML=('IsTXML', 'sum'),
                        NotRefilled=('IsNotRefilled', 'sum'),
                    ).reset_index()

                # --- Ensure numeric types (now that agg_df exists) ---
                numeric_cols = [
                    'EligibleRefills', 'TimelyRefill', 'RefilledButTX_ML', 'NotRefilled',
                    'EligibleWeeklyRefills', 'WeeklyTimelyRefills', 'NotRefilledWeekly'
                ]
                for col in numeric_cols:
                    if col in agg_df.columns:
                        agg_df[col] = pd.to_numeric(agg_df[col], errors='coerce').fillna(0)

                # --- Compute percentages safely (avoid division by zero) ---
                if time_level == 'weekly':
                    agg_df['% Weekly Timely Compliance'] = np.where(
                        agg_df['EligibleWeeklyRefills'] > 0,
                        np.round(agg_df['WeeklyTimelyRefills'] / agg_df['EligibleWeeklyRefills'], 3),
                        0
                    )
                    agg_df['% Not Refilled'] = np.where(
                        agg_df['EligibleWeeklyRefills'] > 0,
                        np.round(agg_df['NotRefilledWeekly'] / agg_df['EligibleWeeklyRefills'], 3),
                        0
                    )
                else:
                    agg_df['% Timely Compliance'] = np.where(
                        agg_df['EligibleRefills'] > 0,
                        np.round(agg_df['TimelyRefill'] / agg_df['EligibleRefills'], 3),
                        0
                    )
                    agg_df['% RefilledButTX_ML'] = np.where(
                        agg_df['EligibleRefills'] > 0,
                        np.round(agg_df['RefilledButTX_ML'] / agg_df['EligibleRefills'], 3),
                        0
                    )
                    agg_df['% Not Refilled'] = np.where(
                        agg_df['EligibleRefills'] > 0,
                        np.round(agg_df['NotRefilled'] / agg_df['EligibleRefills'], 3),
                        0
                    )

                # --- Build refill pivot (RefilledLater / RefilledLaterWeek) ---
                refill_column = 'RefilledLaterWeek' if time_level == 'weekly' else 'RefilledLater'
                # filter rows that have a non-empty value (notna & not empty string)                
                refill_data = source_df[source_df[refill_column].notna()].groupby(
                    group_cols + [refill_column]
                ).size().reset_index(name='Count')

                pivot = refill_data.pivot_table(
                    index=group_cols,
                    columns=refill_column,
                    values='Count',
                    fill_value=0,
                    aggfunc='sum'
                ).reset_index()

                # flatten multiindex columns 
                if isinstance(pivot.columns, pd.MultiIndex):
                    pivot.columns = [
                        col[0] if col[1] == '' else f"{col[1]} {col[0]}"
                        for col in pivot.columns.to_flat_index()
                    ]

                # Merge pivot into agg_df
                agg_df = pd.merge(agg_df, pivot, on=group_cols, how='left')

                refill_cols = [col for col in pivot.columns if col not in group_cols]
                agg_df.attrs['refilled_later_cols'] = refill_cols

                log(f"Unique {time_col}: {source_df[time_col].dropna().unique()}")
                
                return agg_df
            
            def export_by_fac_type_ege_time(df, refill_cols_lookup, formatted_date, export_dir, thread=None):
                os.makedirs(export_dir, exist_ok=True)  #Makes sure the folder to save the files (export_dir) exist

                grouping_values = {}  # build a list of possible grouping levels
                if 'State' in df.columns:
                    grouping_values['State'] = df['State'].dropna().unique()
                if 'SurgeCommand' in df.columns:
                    grouping_values['SurgeCommand'] = df['SurgeCommand'].dropna().unique()
                if 'LGA' in df.columns:
                    grouping_values['LGA'] = df['LGA'].dropna().unique()
                if 'FacType' in df.columns:
                    grouping_values['FacType'] = df['FacType'].dropna().unique()
                    # Only include facilities where FacType is CSCC
                    if 'FacilityName' in df.columns:
                        cscc_facilities = df[df['FacType'] == 'CSCC']['FacilityName'].dropna().unique()
                        grouping_values['FacilityName'] = cscc_facilities
                # Default fallback to IP
                if not grouping_values:
                    grouping_values['IP'] = df['IP'].dropna().unique()
                
                for fac_type in df['FacType'].dropna().unique(): # Loop through each facility type and isolates its records.

                    df_fac = df[df['FacType'] == fac_type]
                    for time_level in df_fac['TimeLevel'].dropna().unique():
                        df_time = df_fac[df_fac['TimeLevel'] == time_level]
                        if df_time.empty:
                            continue
                        group_cols = ['AgeGroup']
                        if 'IP' in df_time.columns:
                            group_cols.insert(0, 'IP')
                        if 'State' in df_time.columns:
                            group_cols.insert(0, 'State')
                        if 'SurgeCommand' in df_time.columns:
                            group_cols.insert(0, 'SurgeCommand')
                        if 'LGA' in df_time.columns:
                            group_cols.insert(0, 'LGA')
                        if 'FacilityName' in df_time.columns:
                            group_cols.insert(0, 'FacilityName')

                        refill_cols = refill_cols_lookup.get((fac_type, time_level), [])                
                        sheets = {}
                        # Always generate pivots for both monthly and weekly
                        if time_level == 'monthly':
                            df_time['AppmtMonthYearLabel'] = pd.to_datetime(df_time['AppmtMonthYear']).dt.strftime('%b %Y')
                            # Convert to datetime, sort, then back to formatted strings
                            month_labels = (
                                pd.to_datetime(df_time['AppmtMonthYearLabel'].dropna().unique(), format="%b %Y")
                                .sort_values().strftime("%b %Y")
                            )
                            for month_label in month_labels:              
                                df_month = df_time[df_time['AppmtMonthYearLabel'] == month_label].copy()
                                if not df_month.empty:                            
                                    refilled_later_cols_for_month = [col for col in refill_cols
                                        if col.startswith(f"Booked {month_label}")  #{month_label} Refilled
                                    ] 
                                    pivot_month = df_month.pivot_table(
                                        index=group_cols,
                                        columns='AppmtMonthYearLabel',
                                        values=[
                                            'EligibleRefills', 'TimelyRefill', '% Timely Compliance',
                                            'RefilledButTX_ML', '% RefilledButTX_ML', 'NotRefilled', '% Not Refilled'
                                        ] + refilled_later_cols_for_month,
                                        fill_value=0,
                                        aggfunc='sum'
                                    )

                                    pivot_month.columns = [' '.join(str(c) for c in col).strip() for col in pivot_month.columns.values]
                                    pivot_month.reset_index(inplace=True)

                                    non_value_cols = group_cols
                                    value_prefix = month_label
                                    value_order = [
                                        f"EligibleRefills {value_prefix}",
                                        f"TimelyRefill {value_prefix}",
                                        f"% Timely Compliance {value_prefix}",
                                        f"RefilledButTX_ML {value_prefix}",
                                        f"% RefilledButTX_ML {value_prefix}",
                                        f"NotRefilled {value_prefix}",
                                        f"% Not Refilled {value_prefix}",
                                    ]
                                    refilled_later_cols_sorted = sorted(
                                        [col for col in pivot_month.columns
                                        if col not in non_value_cols + value_order and "Booked" in col]
                                    )
                                    final_cols = non_value_cols + [col for col in value_order if col in pivot_month.columns] + refilled_later_cols_sorted
                                    pivot_month = pivot_month[[col for col in final_cols if col in pivot_month.columns]]

                                    sheet_name = month_label
                                    sheets[sheet_name[:31]] = pivot_month

            
                        elif time_level == 'weekly':
                            # Extract and sort using a helper key derived from 'AppmtMonthYearWeek'
                            appmt_weeks = (
                                pd.Series(df_time['AppmtMonthYearWeek'].dropna().unique())
                                .sort_values(
                                    key=lambda x: x.str.extract(r'(\w{3}) (\d{4}) - WK (\d+)')
                                                .rename(columns={0: 'month', 1: 'year', 2: 'week'})
                                                .assign(
                                                    month_num=lambda d: pd.to_datetime(d['month'], format='%b').dt.month,
                                                    year=lambda d: d['year'].astype(int),
                                                    week=lambda d: d['week'].astype(int)
                                                )
                                                .apply(lambda r: r['year'] * 10000 + r['month_num'] * 100 + r['week'], axis=1)
                                )
                                .tolist()
                            )

                            for appmt_week in appmt_weeks:
                                df_week = df_time[df_time['AppmtMonthYearWeek'] == appmt_week].copy()
                                if df_week.empty:
                                    continue
                                # Filter refill cols that start with this appointment week
                                refilled_later_cols_for_wk = [
                                    col for col in refill_cols
                                    if isinstance(col, str) and col.startswith(f"Booked {appmt_week}")
                                ]

                                # Clean and ensure numeric types. Replace infinities with NaN first
                                df_week.replace([np.inf, -np.inf], np.nan, inplace=True)
                                # Only fillna(0) for numeric columns to avoid Categorical issues
                                numeric_cols = df_week.select_dtypes(include=['number']).columns
                                df_week[numeric_cols] = df_week[numeric_cols].fillna(0)

                                # Recalculate compliance %s explicitly and safely
                                df_week['% Weekly Timely Compliance'] = np.where(
                                    df_week['EligibleWeeklyRefills'] > 0,
                                    np.round(df_week['WeeklyTimelyRefills'].astype(float) / df_week['EligibleWeeklyRefills'].astype(float), 3),
                                    0.0
                                )
                                df_week['% Not Refilled'] = np.where(
                                    df_week['EligibleWeeklyRefills'] > 0,
                                    np.round(df_week['NotRefilledWeekly'].astype(float) / df_week['EligibleWeeklyRefills'].astype(float), 3),
                                    0.0
                                )
                                # Define expected order of columns
                                value_order = [
                                    'EligibleWeeklyRefills',
                                    'WeeklyTimelyRefills',
                                    '% Weekly Timely Compliance',
                                    'NotRefilledWeekly',
                                    '% Not Refilled'
                                ]

                                # Build final column list
                                cols_to_export = group_cols + [
                                    col for col in value_order if col in df_week.columns
                                ] + refilled_later_cols_for_wk

                                df_export = df_week[cols_to_export]

                                # Finalize sheet name
                                week_str = str(appmt_week).replace('/', '_').replace(' ', '')
                                sheet_name = f"{week_str}"[:31]
                                log(f"✅ Adding sheet: {sheet_name} | Rows: {df_export.shape[0]}")
                                sheets[sheet_name] = df_export

                        if sheets: # Export sheets
                            path1 = Path(export_dir) / f"{time_level.capitalize()} {fac_type} Age Band Summary {formatted_date}.xlsx"
                            with pd.ExcelWriter(path1, engine='xlsxwriter',
                                                engine_kwargs={'options': {'nan_inf_to_errors': True}}) as writer:
                                workbook = writer.book
                                comma_fmt = workbook.add_format({'num_format': '#,##0', 'border': 1})
                                percent_fmt = workbook.add_format({'num_format': '0%', 'border': 1})
                                border = workbook.add_format({'border': 1})
                                header_fmt = workbook.add_format({'bold': True,'border': 2})

                                def write_sheet_month(df, sheet_name):
                                    df = df.replace([np.inf, -np.inf], np.nan)
                                    ws = writer.book.add_worksheet(sheet_name)
                                    writer.sheets[sheet_name] = ws
                                    for col_num, col_name in enumerate(df.columns):
                                        ws.write(0, col_num, col_name, header_fmt)
                                    for row_idx, row in enumerate(df.itertuples(index=False), start=1):
                                        for col_num, value in enumerate(row):
                                            col_name = df.columns[col_num]
                                            if isinstance(value, (int, float)) and ('%' in col_name):
                                                fmt = percent_fmt
                                            elif isinstance(value, (int, float)):
                                                fmt = comma_fmt
                                            else:
                                                fmt = border
                                            ws.write(row_idx, col_num, value, fmt)
                                    for col_num, col_name in enumerate(df.columns):
                                        col_width = max(18, len(str(col_name)) + 2)
                                        ws.set_column(col_num, col_num, col_width)

                                for name, sheet_df in sheets.items():
                                    if not sheet_df.empty:
                                        sheet_df.columns = [col if col else "Unnamed" for col in sheet_df.columns]
                                        write_sheet_month(sheet_df, name)
                        else:
                            log(f"⚠️ No sheets created for {fac_type} - {time_level}")
                

            def run_waterfall_export(df, groupings, export_dir, thread=None):
                df['AppmtMonthYear'] = pd.to_datetime(df['AppmtMonthYear'], errors='coerce')
                os.makedirs(export_dir, exist_ok=True)

                def safe_name(name):
                    return re.sub(r'[\/*?:\[\]]', '_', str(name))[:31] 

                def get_program_quarter_label(date):
                    """Convert a date to program fiscal quarter label like 'Q1 2025' (Oct–Sep year)."""
                    if pd.isna(date):
                        return None
                    dt = pd.to_datetime(date)
                    month = dt.month
                    year = dt.year
                    if 10 <= month <= 12:
                        return f"Q1 FY {year + 1}"
                    elif 1 <= month <= 3:
                        return f"Q2 FY {year}"
                    elif 4 <= month <= 6:
                        return f"Q3 FY {year}"
                    else:  # 7–9
                        return f"Q4 FY {year}"       
                
                def summarize_cascade(group, current_month):
                    expected_cols = [
                        'EligibleRefills', 'RefillTiming', 'IsTimely',
                        'IsNotTimely', 'MissedApptStatus'
                    ]
                    for col in expected_cols:
                        if col not in group.columns:
                            group[col] = None

                    eligible = group[group['EligibleRefills'] == 'Yes']
                    frontload = eligible[eligible['RefillTiming'].str.contains("Frontload", na=False)]
                    same_day = eligible[eligible['RefillTiming'].str.contains("Same Day Refill", na=False)]
                    defaulter = eligible[eligible['RefillTiming'].str.contains("Defaulter", na=False)]
                    timely = eligible[eligible['IsTimely'] == True]
                    missed = eligible[eligible['IsNotTimely'] == True]

                    status_series = group['MissedApptStatus'].dropna().astype(str).str.strip()
                    wk_counts = status_series.value_counts().to_dict()

                    summary = OrderedDict()
                    summary["Scheduled Appointments"] = len(eligible)
                    summary["Front-loaded"] = len(frontload)
                    summary["Same Day Refill"] = len(same_day)
                    summary["Defaulted & Returned <7 Days"] = len(defaulter)
                    summary["Timely Pick Up"] = len(timely)
                    summary["Missed Appointment"] = len(missed)

                    # --- Generate dynamic preferred order ---
                    current_month_dt = pd.to_datetime(current_month)
                    next_month = (current_month_dt + pd.DateOffset(months=1)).strftime('%b %Y')
                    following_month = (current_month_dt + pd.DateOffset(months=2)).strftime('%b %Y')

                    preferred_order = [
                        'Refilled ≥7 Days After Appt',
                        f'Refilled {next_month}',
                        f'Refilled {following_month}'
                    ]

                    # Collect remaining categories (excluding "Not Refilled")
                    remaining = [k for k in wk_counts.keys() if k not in preferred_order and not k.startswith('Not Refilled')]

                    # Sort remaining for consistent output
                    remaining = sorted(remaining)

                    # Final order: preferred + remaining + "Not Refilled" at end
                    final_order = preferred_order + remaining

                    # Add "Not Refilled" categories last (there might be multiple like "Not Refilled Jan 2025")
                    not_refilled_keys = [k for k in wk_counts.keys() if k.startswith('Not Refilled')]
                    final_order.extend(not_refilled_keys)

                    # Add to summary with negative values
                    for k in final_order:
                        if k in wk_counts:
                            summary[k] = -wk_counts[k]

                    return summary

                def summarize_cascade_quarterly(group):
                    expected_cols = [
                        'EligibleRefills', 'RefillTiming', 'IsTimely',
                        'IsNotTimely', 'MissedApptStatus'
                    ]
                    for col in expected_cols:
                        if col not in group.columns:
                            group[col] = None

                    eligible = group[group['EligibleRefills'] == 'Yes']
                    frontload = eligible[eligible['RefillTiming'].str.contains("Frontload", na=False)]
                    same_day = eligible[eligible['RefillTiming'].str.contains("Same Day Refill", na=False)]
                    defaulter = eligible[eligible['RefillTiming'].str.contains("Defaulter", na=False)]
                    timely = eligible[eligible['IsTimely'] == True]
                    missed = eligible[eligible['IsNotTimely'] == True]

                    status_series = group['MissedApptStatus'].dropna().astype(str).str.strip()
                    wk_counts = status_series.value_counts().to_dict()

                    summary = OrderedDict()
                    summary["Scheduled Appointments"] = len(eligible)
                    summary["Front-loaded"] = len(frontload)
                    summary["Same Day Refill"] = len(same_day)
                    summary["Defaulted & Returned <7 Days"] = len(defaulter)
                    summary["Timely Pick Up"] = len(timely)
                    summary["Missed Appointment"] = len(missed)

                    # --- Order for quarterly: Refilled ≥7 first, then Refilled months in chronological order ---
                    early_refilled = 'Refilled ≥7 Days After Appt'
                    refill_keys = [k for k in wk_counts.keys() if k.startswith('Refilled ') and k != early_refilled]
                    not_refilled_keys = [k for k in wk_counts.keys() if k.startswith('Not Refilled')]
                    other_keys = [k for k in wk_counts.keys() if not (k.startswith('Refilled ') or k.startswith('Not Refilled'))]

                    # Sort refill months chronologically
                    def parse_month(key):
                        try:
                            return pd.to_datetime(key.replace('Refilled ', ''), format='%b %Y')
                        except:
                            return pd.Timestamp.max
                    refill_keys_sorted = sorted(refill_keys, key=parse_month)

                    # Final order: early refill → sorted refills → others → not refilled (last)
                    final_order = [early_refilled] + refill_keys_sorted + sorted(other_keys) + not_refilled_keys

                    for k in final_order:
                        if k in wk_counts:
                            summary[k] = -wk_counts[k]

                    return summary
                    
                def split_waterfall_data(data_dict):
                    if not data_dict:
                        return {}  # avoid None or empty
                    if "Missed Appointment" in data_dict:
                        missed_idx = list(data_dict.keys()).index("Missed Appointment") + 1
                        main_dict = dict(list(data_dict.items())[:missed_idx])
                        refill_dict = {
                            k: v for k, v in list(data_dict.items())[missed_idx:]
                            if "refilled" in k.lower() or "≥7" in k or "not refilled" in k.lower() or "dead" in k.lower() or "stopped" in k.lower() or "transferred out" in k.lower() or "iit" in k.lower()
                        }
                        return {**main_dict, **refill_dict}
                    return data_dict  
            
                def create_waterfall_chart(data_dict, title):
                    # Preprocess data using split_waterfall_data
                    data_dict = split_waterfall_data(data_dict)

                    labels = list(data_dict.keys())
                    values = list(data_dict.values())
                    
                    measures = ["total" if label != "Missed Appointment" else "total" for label in labels[:labels.index("Missed Appointment") + 1]] \
                                + ["relative"] * (len(labels) - labels.index("Missed Appointment") - 1)
                    cumulative, running_total = [], 0
                    for v, m in zip(values, measures):
                        if m == "total":
                            cumulative.append(v)
                            running_total = v
                        else:
                            running_total += v
                            cumulative.append(running_total)

                    starts = [0] + cumulative[:-1]
                    ends = cumulative
                    mids = [(s + e) / 2 for s, e in zip(starts, ends)]

                    colors = []
                    for v, label in zip(values, labels):
                        label_lower = label.lower()
                        if "dead" in label_lower:
                            colors.append("crimson")
                        elif "transferred" in label_lower or "stopped" in label_lower:
                            colors.append("orangered")
                        elif "missed" in label_lower:
                            colors.append("goldenrod")
                        elif "timely" in label_lower:
                            colors.append("mediumseagreen")
                        elif "refilled" in label_lower or "iit" in label_lower or "not refilled" in label_lower:
                            colors.append("darkorange")
                        else:
                            colors.append("forestgreen")

                    percentages = [f"{(v / values[0] * 100):.1f}%" if i > 0 and values[0] else "" for i, v in enumerate(values)]

                    source = ColumnDataSource(data=dict(
                        labels=labels,
                        starts=starts,
                        ends=ends,
                        mids=mids,
                        colors=colors,
                        value_labels=[f"{abs(v):,}" for v in values],
                        percentage=percentages,
                        # Dynamic offsets based on direction of bar
                        value_y_offset=[-10 if v > 0 else 15 for v in values],
                        percent_y_offset=[10 if v > 0 else -25 for v in values]
                    ))

                    p = figure(x_range=labels, height=450, width=1200, title=title, toolbar_location="above",
                        tools="tap,pan,box_zoom,wheel_zoom,reset,save")

                    p.vbar(x='labels', top='ends', bottom='starts', width=0.6, color='colors', source=source)
                    p.add_tools(HoverTool(tooltips=[("Label", "@labels"), ("Value", "@value_labels"), ("% Scheduled", "@percentage")]))
                    # Percentage labels (above or below depending on sign)
                    p.add_layout(LabelSet(x='labels', y='ends',  # top of each bar
                        text='percentage', y_offset=12,  # slightly above
                        source=source, text_align='right', text_font_size="9pt"))
                    # Value labels (centered in bar)
                    p.add_layout(LabelSet(x='labels', y='mids', text='value_labels', y_offset='value_y_offset', source=source,
                        text_align='left', text_font_size="10pt"))
                    p.yaxis.axis_label = "Number of Clients"
                    # Format y-axis with thousand separators
                    # p.yaxis.formatter = FuncTickFormatter(code="""
                    #     return tick.toLocaleString();
                    # """)
                    p.xaxis.major_label_orientation = 1.0
                    p.grid.grid_line_color = None
                    p.toolbar.logo = None
                    p.toolbar.autohide = True
                    p.outline_line_color = None
                    p.title.text_font_size = '11pt'
                    return p
            
                chart_registry = {}
                grouping_values = {}
                if 'State' in groupings:
                    grouping_values['State'] = df['State'].dropna().unique()
                if 'SurgeCommand' in groupings:
                    grouping_values['SurgeCommand'] = df['SurgeCommand'].dropna().unique()
                if 'LGA' in groupings:
                    grouping_values['LGA'] = df['LGA'].dropna().unique()
                if 'FacType' in groupings:
                    grouping_values['FacType'] = df['FacType'].dropna().unique()
                    # Only include facilities where FacType is CSCC
                    if 'FacilityName' in df.columns:
                        cscc_facilities = df[df['FacType'] == 'CSCC']['FacilityName'].dropna().unique()
                        grouping_values['FacilityName'] = cscc_facilities
                if 'FacilityName' in groupings:
                    for state in df['State'].dropna().unique():
                        facilities = df[df['State'] == state]['FacilityName'].dropna().unique()
                        grouping_values[f"Facility_{state}"] = facilities

                # Default fallback to IP
                if not grouping_values:
                    grouping_values['IP'] = df['IP'].dropna().unique()

                for group_type, group_values in grouping_values.items():
                    for group_value in sorted(group_values):
                        if group_type.startswith("Facility_"):
                            state = group_type.split("_", 1)[1]
                            group_df = df[(df['State'] == state) & (df['FacilityName'] == group_value)]
                            # All facilities in a state share the same HTML file
                            group_key = f"{state} facilities by months"  
                        else:
                            group_df = df[df[group_type] == group_value]
                            group_key = f"{group_type}_months" if group_type in ['State', 'SurgeCommand', 'LGA', 'FacType'] else f"{safe_name(group_value)}_Waterfall"
                        
                        for month in sorted(group_df['AppmtMonthYear'].dropna().unique()):
                            df_month = group_df[group_df['AppmtMonthYear'] == month]
                            month_label = pd.to_datetime(month).strftime("%b %Y")                    
                            title = f"{group_value} ARV Appointment Cascade: {month_label}"
                            # chart = create_waterfall_chart(summarize_cascade(df_month), title)
                            chart = create_waterfall_chart(summarize_cascade(df_month, current_month=month), title)
                            html_content = file_html(chart, CDN, title)
                            chart_registry.setdefault(group_key, []).append((group_type, group_value, month_label, chart, html_content))

                for group_key, charts in chart_registry.items():
                    ppt = Presentation()
                    wb = Workbook()
                    wb.remove(wb.active)
                    temp_png_paths = []

                    for group_type, group_value, month_label, chart, html_content in charts:
                        slide_title = f"{group_value} {month_label}"
                        fname_base = f"{group_type}_{group_value}_{month_label}".replace(" ", "_").replace("/", "-")
                        png_path = os.path.join(export_dir, f"{fname_base}.png")
                        html_path = os.path.abspath(os.path.join(export_dir, f"{group_key}.html"))

                        try:
                            chrome_options = Options()
                            chrome_options.add_argument("--headless")
                            chrome_options.add_argument("--no-sandbox")
                            chrome_options.add_argument("--disable-gpu")
                            chrome_options.add_argument("--disable-dev-shm-usage")
                            driver = webdriver.Chrome(options=chrome_options)
                            export_png(chart, filename=png_path, webdriver=driver, height=600, width=1800)
                            driver.quit()
                        except Exception as e:
                            log(f"❌ PNG export failed for {group_value} {month_label}: {e}")
                            continue

                        with open(html_path, "a", encoding="utf-8") as f:
                            f.write(f"<h2>{slide_title}</h2>\n")
                            f.write(file_html(chart, CDN, slide_title))

                        slide = ppt.slides.add_slide(ppt.slide_layouts[5])
                        slide.shapes.add_picture(png_path, Inches(0.5), Inches(1.0), width=Inches(9))
                        textbox = slide.shapes.add_textbox(Inches(0.5), Inches(6.5), Inches(9), Inches(1))
                        text_frame = textbox.text_frame
                        p = text_frame.paragraphs[0]
                        run = p.add_run()
                        run.text = "Open Interactive HTML Chart"
                        run.hyperlink.address = html_path

                        sheet_name = safe_name(f"{group_value} {month_label}")
                        sheet = wb.create_sheet(title=sheet_name)
                        sheet.add_image(ExcelImage(png_path), "A1")
                        sheet.cell(row=33, column=1).value = "Link to interactive HTML chart"
                        sheet.cell(row=34, column=1).value = "Click to open"
                        fixed_path = "file:///" + html_path.replace('\\', '/')
                        sheet.cell(row=34, column=1).hyperlink = fixed_path
                        sheet.cell(row=34, column=1).style = "Hyperlink"

                        temp_png_paths.append(png_path)

                    wb.save(os.path.join(export_dir, f"{group_key}.xlsx"))
                    ppt.save(os.path.join(export_dir, f"{group_key}.pptx"))

                    for png_path in temp_png_paths:
                        if os.path.exists(png_path):
                            os.remove(png_path)

                # === ADD QUARTERLY WATERFALL EXPORTS HERE ===
                # Add ProgramQuarter column
                df['ProgramQuarter'] = df['AppmtMonthYear'].apply(get_program_quarter_label)

                quarterly_chart_registry = {}

                for group_type, group_values in grouping_values.items():
                    for group_value in sorted(group_values):
                        if group_type.startswith("Facility_"):
                            state = group_type.split("_", 1)[1]
                            group_df = df[(df['State'] == state) & (df['FacilityName'] == group_value)]
                            group_key = f"{state}_Quarterly"
                        else:
                            group_df = df[df[group_type] == group_value]
                            group_key = f"{group_type}_Quarterly"

                        # Group by program quarter
                        for quarter in sorted(group_df['ProgramQuarter'].dropna().unique()):
                            df_q = group_df[group_df['ProgramQuarter'] == quarter]
                            title = f"{group_value} ARV Appointment Cascade: {quarter}"
                            summary = summarize_cascade_quarterly(df_q)
                            chart = create_waterfall_chart(summary, title)
                            html_content = file_html(chart, CDN, title)
                            quarterly_chart_registry.setdefault(group_key, []).append(
                                (group_type, group_value, quarter, chart, html_content)
                            )

                # Export quarterly charts (PPTX, XLSX, HTML, PNG)
                for group_key, charts in quarterly_chart_registry.items():
                    ppt = Presentation()
                    wb = Workbook()
                    wb.remove(wb.active)
                    temp_png_paths = []

                    for group_type, group_value, quarter, chart, html_content in charts:
                        slide_title = f"{group_value} {quarter}"
                        fname_base = f"{group_type}_{group_value}_{quarter}".replace(" ", "_").replace("/", "-")
                        png_path = os.path.join(export_dir, f"{fname_base}.png")
                        html_path = os.path.abspath(os.path.join(export_dir, f"{group_key}_Quarterly.html"))

                        try:
                            chrome_options = Options()
                            chrome_options.add_argument("--headless")
                            chrome_options.add_argument("--no-sandbox")
                            chrome_options.add_argument("--disable-gpu")
                            chrome_options.add_argument("--disable-dev-shm-usage")
                            driver = webdriver.Chrome(options=chrome_options)
                            export_png(chart, filename=png_path, webdriver=driver, height=600, width=1800)
                            driver.quit()
                        except Exception as e:
                            log(f"❌ PNG export failed for quarterly {slide_title}: {e}")
                            continue

                        with open(html_path, "a", encoding="utf-8") as f:
                            f.write(f"<h2>{slide_title}</h2>\n")
                            f.write(file_html(chart, CDN, slide_title))

                        slide = ppt.slides.add_slide(ppt.slide_layouts[5])
                        slide.shapes.add_picture(png_path, Inches(0.5), Inches(1.0), width=Inches(9))
                        textbox = slide.shapes.add_textbox(Inches(0.5), Inches(6.5), Inches(9), Inches(1))
                        text_frame = textbox.text_frame
                        p = text_frame.paragraphs[0]
                        run = p.add_run()
                        run.text = "Open Interactive HTML Chart"
                        run.hyperlink.address = html_path

                        sheet_name = safe_name(f"{group_value} {quarter}")
                        sheet = wb.create_sheet(title=sheet_name)
                        sheet.add_image(ExcelImage(png_path), "A1")
                        sheet.cell(row=33, column=1).value = "Link to interactive HTML chart"
                        sheet.cell(row=34, column=1).value = "Click to open"
                        fixed_path = "file:///" + html_path.replace('\\', '/')
                        sheet.cell(row=34, column=1).hyperlink = fixed_path
                        sheet.cell(row=34, column=1).style = "Hyperlink"

                        temp_png_paths.append(png_path)

                    # Save files
                    wb.save(os.path.join(export_dir, f"{group_key}_Quarterly.xlsx"))
                    ppt.save(os.path.join(export_dir, f"{group_key}_Quarterly.pptx"))

                    # Cleanup PNGs
                    for png_path in temp_png_paths:
                        if os.path.exists(png_path):
                            os.remove(png_path)

                log("✅ Quarterly waterfall exports completed.")                

            exported_files = []

            if export_groupings:                
                        export_file = merged_refills_list                
                        try:
                            log("🔁 Exporting summary tables by appointment months/weeks...")
                            progress(60)
                            
                            run_waterfall_export(export_file, groupings=export_groupings, export_dir=base_export_dir, thread=thread)                    
                            # log("✅ Waterfall exports completed.")
                            df_all, refill_cols_lookup = generate_ip_state_fac_pivot(merged_refills_list, groupings=export_groupings)

                            # --- Prepare shared vars ---
                            grouping_suffix = "_".join(export_groupings) if export_groupings else "IP"
                            # formatted_date = formatted_date.strftime("%#d %b %Y")  # Windows; use %-d on Unix

                            line_list_dir = base_export_dir / "line_list_and_raw_aggregates"
                            line_list_dir.mkdir(parents=True, exist_ok=True)

                            # --- Export Weekly Agg & Raw ---
                            time_level = "weekly"
                            fname_agg = f"{time_level.capitalize()}_{grouping_suffix}_agg_{formatted_date}.xlsx"
                            fname_raw = f"{time_level.capitalize()}_{grouping_suffix}_LineList_{formatted_date}.xlsx"

                            # Pattern match for any similar existing files (ignore grouping suffix)
                            agg_pattern = f"{time_level.capitalize()}_*_agg_{formatted_date}.xlsx"
                            raw_pattern = f"{time_level.capitalize()}_*_LineList_{formatted_date}.xlsx"

                            existing_agg_files = list(line_list_dir.glob(agg_pattern))
                            existing_raw_files = list(line_list_dir.glob(raw_pattern))

                            # Skip export if similar file already exists
                            if existing_agg_files:
                                log(f"⚠️ Skipping aggregated weekly export — file already exists: {existing_agg_files[0].name}")
                            else:
                                df_agg = df_all[df_all['TimeLevel'] == time_level]
                                if not df_agg.empty:
                                    df_agg = df_agg.loc[:, df_agg.columns.to_series().apply(lambda c: str(c).strip() != "")]
                                    df_agg = df_agg.dropna(axis=1, how="all")
                                    df_agg.to_excel(line_list_dir / fname_agg, index=False)
                                    log(f"✅ Exported weekly aggregate file: {fname_agg}")

                            if existing_raw_files:
                                log(f"⚠️ Skipping raw weekly export — file already exists: {existing_raw_files[0].name}")
                            else:
                                time_col = "AppmtMonthYearWeek"
                                df_raw = merged_refills_list[merged_refills_list[time_col].notna()].copy()
                                if not df_raw.empty:
                                    df_raw = df_raw.loc[:, df_raw.columns.to_series().apply(lambda c: str(c).strip() != "")]
                                    df_raw.to_excel(line_list_dir / fname_raw, index=False)
                                    log(f"✅ Exported weekly line list file: {fname_raw}")   

                            # --- Monthly Non-AgeGroup Summary ---
                            df_non_age = df_all[df_all.get('SummaryType', '') == 'Monthly_Compliance'].copy()
                            if not df_non_age.empty:
                                log("Exporting Monthly Non-AgeGroup Summary (one sheet per month)...")

                                # Drop columns with no header or all-NaN values
                                df_non_age = df_non_age.loc[:, df_non_age.columns.to_series().apply(lambda c: str(c).strip() != "")]
                                df_non_age = df_non_age.dropna(axis=1, how='all')

                                # Ensure month label column exists
                                if 'AppmtMonthYear' in df_non_age.columns:
                                    df_non_age['AppmtMonthYearLabel'] = pd.to_datetime(df_non_age['AppmtMonthYear']).dt.strftime('%b %Y')
                                elif 'AppmtMonthYearLabel' not in df_non_age.columns:
                                    df_non_age['AppmtMonthYearLabel'] = 'Unknown'

                                # Prepare output file
                                fname_non_age = f"MonthlySummary_{grouping_suffix}_agg_{formatted_date}.xlsx"
                                workbook_path = Path(base_export_dir) / fname_non_age

                                # Sort months chronologically
                                month_order = (
                                    pd.to_datetime(df_non_age['AppmtMonthYearLabel'].dropna().unique(), format="%b %Y")
                                    .sort_values()
                                    .strftime("%b %Y")
                                    .tolist()
                                )

                                # Write each month’s data to a separate sheet
                                with pd.ExcelWriter(workbook_path, engine='xlsxwriter') as writer:
                                    for month_label in month_order:
                                        df_month = df_non_age[df_non_age['AppmtMonthYearLabel'] == month_label].copy()
                                        if df_month.empty:
                                            continue

                                        # Remove empty columns
                                        df_month = df_month.loc[:, df_month.columns.to_series().apply(lambda c: str(c).strip() != "")]
                                        df_month = df_month.dropna(axis=1, how='all')

                                        # Parse current booked month (e.g., "Oct 2025") as a date for comparison
                                        booked_month_dt = pd.to_datetime(month_label, format="%b %Y")

                                        cols_to_keep = []
                                        for col in df_month.columns:
                                            # Always exclude metadata columns
                                            if col in {"AppmtMonthYear", "TimeLevel", "SummaryType", "AppmtMonthYearLabel"}:
                                                continue

                                            # Keep all non-RefilledLater columns
                                            if not col.startswith("RefilledLater:"):
                                                cols_to_keep.append(col)
                                                continue

                                            # Skip unwanted categories like "≥7 Days After Appt"
                                            if "≥7 Days After Appt" in col:
                                                continue

                                            # Extract the refill month-year part: 
                                            # e.g., "RefilledLater: Refilled Nov 2025" → "Nov 2025"
                                            try:
                                                refill_part = col.replace("RefilledLater: Refilled ", "").strip()
                                                refill_month_dt = pd.to_datetime(refill_part, format="%b %Y")
                                                
                                                # Only keep if refill happened AFTER the booked month
                                                if refill_month_dt > booked_month_dt:
                                                    cols_to_keep.append(col)
                                                # else: skip (same month or past)
                                            except:
                                                # If format doesn't match (unexpected), skip the column
                                                continue

                                        # Apply filtered columns
                                        df_month = df_month[cols_to_keep]

                                        # 📝 Sheet name (Excel-safe)
                                        sheet_name = str(month_label)[:31]
                                        df_month.to_excel(writer, index=False, sheet_name=sheet_name)

                                        # 🎨 Apply percentage format to relevant columns
                                        workbook = writer.book
                                        worksheet = writer.sheets[sheet_name]
                                        percent_fmt = workbook.add_format({'num_format': '0.0%'})
                                        for col_idx, col_name in enumerate(df_month.columns):
                                            if '%' in col_name:
                                                worksheet.set_column(col_idx, col_idx, 15, percent_fmt)

                                        log(f"✅ Added sheet: {sheet_name} | Rows: {df_month.shape[0]} | Cols: {df_month.shape[1]}")

                                log(f"✅ Exported Monthly Non-AgeGroup Summary: {fname_non_age}")

                            else:
                                log("No MonthlySummary summary data to export.")

                            # --- Weekly Summary Workbook ---
                            try:
                                df_weekly_summary = df_all[
                                    (df_all.get('TimeLevel', '') == 'weekly') &
                                    (df_all.get('SummaryType', '') == 'Weekly_Compliance')
                                ].copy()

                                if not df_weekly_summary.empty:
                                    log("Exporting Weekly Summary Workbook (per week per month)...")

                                    # Clean up columns
                                    df_weekly_summary = df_weekly_summary.loc[:, df_weekly_summary.columns.to_series().apply(lambda c: str(c).strip() != "")]
                                    df_weekly_summary = df_weekly_summary.dropna(axis=1, how='all')
                                    df_weekly_summary = df_weekly_summary.loc[:, df_weekly_summary.notna().any()]

                                    # Sort weeks
                                    appmt_weeks = (
                                        pd.Series(df_weekly_summary['AppmtMonthYearWeek'].dropna().unique())
                                        .sort_values(
                                            key=lambda x: x.str.extract(r'(\w{3}) (\d{4}) - WK (\d+)')
                                                        .rename(columns={0: 'month', 1: 'year', 2: 'week'})
                                                        .assign(
                                                            month_num=lambda d: pd.to_datetime(d['month'], format='%b').dt.month,
                                                            year=lambda d: d['year'].astype(int),
                                                            week=lambda d: d['week'].astype(int)
                                                        )
                                                        .apply(lambda r: r['year'] * 10000 + r['month_num'] * 100 + r['week'], axis=1)
                                        )
                                        .tolist()
                                    )

                                    fname_weekly_workbook = f"Weekly Compliance Summary_{grouping_suffix}_{formatted_date}.xlsx"
                                    workbook_path = Path(base_export_dir) / fname_weekly_workbook

                                    with pd.ExcelWriter(workbook_path, engine='xlsxwriter') as writer:
                                        for appmt_week in appmt_weeks:
                                            df_week = df_weekly_summary[df_weekly_summary['AppmtMonthYearWeek'] == appmt_week].copy()
                                            if df_week.empty:
                                                continue

                                            # Remove empty columns
                                            df_week = df_week.loc[:, df_week.columns.to_series().apply(lambda c: str(c).strip() != "")]
                                            df_week = df_week.dropna(axis=1, how='all')

                                            # Build cols_to_keep (using the "exclude same week" logic that worked)
                                            current_week_label = appmt_week.strip()

                                            cols_to_keep = []
                                            current_start, current_end = parse_week_label(current_week_label)

                                            for col in df_week.columns:
                                                if col in {"TimeLevel", "SummaryType", "AppmtMonthYearWeek"}:
                                                    continue
                                                if not col.startswith("RefilledLaterWeek:"):
                                                    cols_to_keep.append(col)
                                                    continue
                                                if "≥7 Days After Appt" in col:
                                                    continue
                                                if not col.startswith("RefilledLaterWeek: Refilled "):
                                                    continue
                                                refill_week_label = col[len("RefilledLaterWeek: Refilled "):].strip()

                                                refill_start, refill_end = parse_week_label(refill_week_label)

                                                # Keep only if refill week starts after the appointment week ends
                                                if refill_start is None or current_end is None:
                                                    continue
                                                if refill_start <= current_end:
                                                    # Refill happened before or during the same week → skip
                                                    continue
                                                
                                                # if refill_week_label == current_week_label:
                                                #     continue
                                                cols_to_keep.append(col)

                                            # SORT RefilledLaterWeek columns chronologically
                                            non_refill_cols = [c for c in cols_to_keep if not c.startswith("RefilledLaterWeek:")]
                                            refill_cols = [c for c in cols_to_keep if c.startswith("RefilledLaterWeek:")]
                                            
                                            # Only sort if there are refill columns
                                            if refill_cols:
                                                # Map month abbreviations to numbers (case-insensitive just in case)
                                                month_map = {
                                                    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4,
                                                    'may': 5, 'jun': 6, 'jul': 7, 'aug': 8,
                                                    'sep': 9, 'oct': 10, 'nov': 11, 'dec': 12
                                                }

                                                def parse_refill_col(col):
                                                    try:
                                                        # Example: "RefilledLaterWeek: Refilled Dec 2025 - WK 3"
                                                        s = col.replace("RefilledLaterWeek: Refilled", "").strip()
                                                        # Now s = "Dec 2025 - WK 3"
                                                        m = re.match(r'([A-Za-z]{3})\s+(\d{4})\s*-\s*WK\s*(\d+)', s)
                                                        if not m:
                                                            return (9999, 99, 99)
                                                        mon_abbr, year, week = m.groups()
                                                        month_num = month_map.get(mon_abbr.lower(), 99)
                                                        return (int(year), month_num, int(week))
                                                    except:
                                                        return (9999, 99, 99)

                                                # Sort refill columns by (year, month, week)
                                                refill_cols_sorted = sorted(refill_cols, key=parse_refill_col)
                                                cols_to_keep = non_refill_cols + refill_cols_sorted

                                            df_week = df_week[cols_to_keep]

                                            # Clean sheet name
                                            week_str = str(appmt_week).replace('/', '_').replace(' ', '')
                                            sheet_name = week_str[:31]

                                            # Export and format percentage columns
                                            df_week.to_excel(writer, index=False, sheet_name=sheet_name)
                                            workbook = writer.book
                                            worksheet = writer.sheets[sheet_name]
                                            percent_fmt = workbook.add_format({'num_format': '0.0%'})
                                            for col_idx, col_name in enumerate(df_week.columns):
                                                if '%' in col_name:
                                                    worksheet.set_column(col_idx, col_idx, 15, percent_fmt)

                                            log(f"✅ Added sheet: {sheet_name} | Rows: {df_week.shape[0]} | Cols: {df_week.shape[1]}")
                                    
                                    log(f"✅ Exported Weekly Summary Workbook: {fname_weekly_workbook}")

                            except Exception as e:
                                log(f"❌ Weekly summary export failed: {e}")

                            export_by_fac_type_ege_time(df_all, refill_cols_lookup, formatted_date=formatted_date, export_dir=base_export_dir)
                            log("✅ Table exports completed.") 
                            thread.progress.emit(100)
        
                            # Log exported files
                            try:
                                # List files in base export dir
                                base_files = [f"• {p.name}" for p in Path(base_export_dir).iterdir() if p.is_file()]
                                # Include files in 'line_lists' subfolder if it exists
                                line_list_files = []
                                if line_list_dir.exists():
                                    line_list_files = [f"  └─ {p.name}" for p in line_list_dir.iterdir() if p.is_file()]

                                files_list = '\n'.join(base_files + line_list_files)
                                log(f"📁 Exported Files:\n{files_list}")
                            except Exception as e:
                                log(f"⚠️ Could not list exported files: {e}")

                        except Exception as e:
                                        log(f"❌ Export failed: {e}")
                                        traceback.print_exc()
            else:
                log("No chart grouping selected.")  

            # return exported_files
            result =  {
                "elapsed": (time.time() - start_time)/ 60, # round(time.time() - start_time, 2)
                "exported_files": exported_files,
                "export_dir": str(base_export_dir)
            }
            return result 
                         
        except Exception as e:
            return {
                "error": str(e),
                "traceback": traceback.format_exc(),
                "logs": [f"Processing error: {e}"]
            } 

