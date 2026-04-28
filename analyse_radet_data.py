from datetime import timedelta
import pandas as pd
import numpy as np
import time
import traceback

def process_data_task(params, thread=None):
        """
        Pure data processing function — NO self, NO Qt, NO GUI.
        Runs safely in background thread.
        """
        NMRS = params["NMRS"]
        prev_quarter = params["prev_quarter"]
        curr_quarter = params["curr_quarter"]
        Visit_ART = params["Visit_ART"]
        current_qtr_start = params["current_qtr_start"]
        current_qtr_end = params["current_qtr_end"]
        curr_year = params["curr_year"]

        try:        
            from io import StringIO
            buffer = StringIO()
            logs = []
            logs.append("Imported data info:")
            buffer = StringIO()
            NMRS.info(buf=buffer)
            logs.append(buffer.getvalue())            

            start_time = time.time()

            # Simulate progress while loading
            for i in range(20, 90, 10):
                if thread:
                    thread.progress.emit(i)
                time.sleep(0.05)                 

            # Convert columns to datetime
            cols = [
                'Date_Enrolled', 'ARTStartDate', 'LastPickupDate', 'NextAppmt', 'DateOfCurrentVL',
                'Date_Result_Received', 'Last_VL_Sample_Date', 'Initial_CD4_Date',
                'Last_CD4_Date', 'DOB', 'Next_Pickup_Date', 'Last_Weight_Date', 'Biometrics_Captured',
                'Date_Last_Recaptured', 'Date_IPT_start', 'Date_of_Outcome', 'Last_Clinic_Visit_Date',
                'Next_Clinical_Appt_Date', 'Last_TB_Screening_Date', 'Date_TB_Investig', 'Tracking_Date',
                'Date_of_Termination', 'Last_EAC_Session_Date', 'Date_VL_Before_EAC', 'Date_VL_After_EAC'
            ]
            for col in cols:
                NMRS[col] = pd.to_datetime(NMRS[col], errors='coerce')

            buffer2 = StringIO()
            logs.append("Cleaned data info:")            
            NMRS.info(buf=buffer2)
            logs.append(buffer2.getvalue())

            max_values = NMRS[cols].max()
            logs.append("Most recent dates from imported data:")
            logs.append(max_values.to_string())

            logs.append(f"Previous qtr started: {params['rtt_qtr_start']}")
            logs.append(f"Previous qtr ended: {params['RTT_ReportDate']}")

            RTT_df = NMRS[NMRS.q == prev_quarter].copy()
            RTT_df_2 = RTT_df
            # Rename LastPickupDate and DaysOfARVRefill
            RTT_df_2.rename(columns = {'LastPickupDate':'LastPickup_Before_RTT', 
                            'DaysOfARVRefill':'ARV_Refill_Before_RTT'}, inplace = True)
            # To Define Appointment before RTT (Last Drug Pickup Date + ARV Refill Days)
            RTT_df_2.loc[:, 'NextAppointmentRTT'] = RTT_df_2 ['LastPickup_Before_RTT'] + pd.to_timedelta(RTT_df_2 ['ARV_Refill_Before_RTT'], unit='D')
            # To Define Expected Pickup Date before RTT (Next Appointment + 28 Days Before IIT)
            RTT_df_2['ExpectedPickupRTT'] = RTT_df_2['NextAppointmentRTT'] + np.timedelta64(28, 'D')
            RTT_df_3 = RTT_df_2[RTT_df_2['LastPickup_Before_RTT'].notnull()]
            RTT_df_4 = RTT_df_3[RTT_df_3['FacilityName'] != '']
            RTT_df_4.rename(columns = {'CurrentARTStatus_28Days':'RTTStatus', 
                            'Date_of_Termination':'RTTDate_of_Termination'}, inplace = True)

            #Keep RTT Dataset
            My_RTT = RTT_df_4.filter(['IP', 'FacilityName', 'Pepid', 'Pepid_datim', 'LastPickup_Before_RTT', 
                                        'ARV_Refill_Before_RTT', 'NextAppointmentRTT', 'ExpectedPickupRTT', 
                                        'RTTStatus', 'RTTDate_of_Termination'
                                        ])            

            NMRS_df = NMRS[NMRS.q == curr_quarter].copy()

            logs.append(f"The current analysis snapshot was as of: {Visit_ART}")
            logs.append(f"The current qtr started: {current_qtr_start}")
            logs.append(f"Current qtr end date: {current_qtr_end}")

            NMRS_df_2=NMRS_df

            #AgeGroup
            bins = [-0.001,1,5,10,15,20,25,30,35,40,45,50,55,60,65,140] 
            labels = ['<1', '01_04', '05_09', '10_14', '15_19', '20_24', '25_29', '30_34', '35_39', '40_44', 
                    '45_49', '50_54', '55_59', '60_64', '65+'] 
            NMRS_df_2['AgeGroup'] = pd.cut(NMRS_df_2['CurrentAge'], bins=bins, labels=labels, right=False)

            #AgeGroup2
            bins_2 = [-0.001,15,140]
            labels_2 = ['<15', '15+']
            NMRS_df_2['AgeGroup2'] = pd.cut(NMRS_df_2['CurrentAge'], bins=bins_2, labels=labels_2, right=False)

            conditions_age = [(NMRS_df_2.AgeAtStartofART <= 5)]
            value = [NMRS_df_2['AgeAtStart_InMonth']]
            NMRS_df_2['AgeAtStart_InMonth'] = np.select(conditions_age, value, default=float('NaN'))

            MthsOfARVRefil = round(NMRS_df_2.DaysOfARVRefill/28)
            NMRS_df_2['MthsOfARVRefil'] = MthsOfARVRefil

            ExpectedPickupCal28 = NMRS_df_2['NextAppmt'] + np.timedelta64(28, 'D')
            NMRS_df_2['ExpectedPickupCal28']=ExpectedPickupCal28                
            
            # REPORT DUE CLINICAL VISITS
            condition = [(NMRS_df_2['NextAppmt'] >= NMRS_df_2['current_qtr_start']) & 
                        (NMRS_df_2['NextAppmt'] <= NMRS_df_2['current_qtr_end'])]
            value = ['Yes']
            NMRS_df_2['DueAppointment'] = np.select(condition, value, default='')

            # To investigate drug pickups before ART initiation
            art_start_pickup = NMRS_df_2[(NMRS_df_2.ARTStartDate > NMRS_df_2.LastPickupDate) & (NMRS_df_2.LastPickupDate >= NMRS_df_2.current_qtr_start)]
            # investigate_DOB = NMRS_df_2[(NMRS_df_2.DOB > NMRS_df_2.LastPickupDate) & NMRS_df_2.CurrentARTStatus_28Days=='Active']

            Time_Duration = NMRS_df_2['Visit_ART'] - timedelta(days = 180)  # Subtracting months with the timedelta function
            NMRS_df_2['Time_Duration'] = Time_Duration

            investigate_refill = NMRS_df_2[(NMRS_df_2.CurrentARTStatus_28Days=='In-Active') & (NMRS_df_2.LastPickupDate.notnull()) 
                                            & (NMRS_df_2['DaysOfARVRefill'].isna()) & (NMRS_df_2.LastPickupDate >= NMRS_df_2.Time_Duration)]

            # CURRENT QUATER TX_RTT 
            ##Drop variables that appear on left df to avoid suffixes _x, _y 
            My_RTT=My_RTT.drop(['IP', 'FacilityName', 'Pepid'], axis = 1)

            # Merging RTT and current qtr data
            NMRS_df_3 = pd.merge(NMRS_df_2, My_RTT, on='Pepid_datim', how='left')

            # To Calculate how long client has being on ART in the qtr for VL eligibility
            date_diff2 = NMRS_df_3.current_qtr_end - NMRS_df_3.ARTStartDate
            NMRS_df_3['date_diff2'] = date_diff2

            #Convert date difference into days
            NMRS_df_3['ART_Duration'] = NMRS_df_3 ['date_diff2'] / np.timedelta64(1,'D')

            # To Calculate how long client was IIT before returning to TX
            date_diff3 = NMRS_df_3.LastPickupDate - NMRS_df_3.ExpectedPickupRTT
            NMRS_df_3['date_diff3'] = date_diff3

            #Convert date difference into days
            NMRS_df_3['IIT_Duration_B4_TX_RTT'] = NMRS_df_3 ['date_diff3'] / np.timedelta64(1,'D')

            condition_rtt = [((NMRS_df_3['RTTStatus'] == 'Dead') | (NMRS_df_3['RTTStatus'] == 'In-Active') | 
                            (NMRS_df_3['RTTStatus'] == 'Stopped') | (NMRS_df_3['RTTStatus'] == 'Transferred Out')) & 
                            ((NMRS_df_3['CurrentARTStatus_28Days'] == 'Active') &
                            (NMRS_df_3['LastPickupDate'] >= NMRS_df_3['current_qtr_start']) &
                            (NMRS_df_3['LastPickupDate'] <= NMRS_df_3['Visit_ART']))]
            value_rtt = ['Yes']
            NMRS_df_3['TX_RTT'] = np.select(condition_rtt, value_rtt, default='')

            condition_rtt2 = [(NMRS_df_3['TX_RTT'] == 'Yes') & (NMRS_df_3['IIT_Duration_B4_TX_RTT'] < 90),
                            (NMRS_df_3['TX_RTT'] == 'Yes') & (NMRS_df_3['IIT_Duration_B4_TX_RTT'] >= 90) &
                            (NMRS_df_3['IIT_Duration_B4_TX_RTT'] < 180),
                            ((NMRS_df_3['TX_RTT'] == 'Yes') & (NMRS_df_3['IIT_Duration_B4_TX_RTT'] >= 180) |
                            (NMRS_df_3['TX_RTT'] == 'Yes') & (NMRS_df_3['IIT_Duration_B4_TX_RTT'].isna()))
                            ]
            value_rtt2 = ['RTT, <3 months IIT', 'RTT, 3-5 months IIT', 'RTT, 6 months+ IIT'] 
            NMRS_df_3['TX_RTT_Outcome'] = np.select(condition_rtt2, value_rtt2, default='')

            # TX_NEW
            condition_new = [(NMRS_df_3['ARTStartDate'] >= NMRS_df_3['current_qtr_start']) 
                            & (NMRS_df_3['ARTStartDate'] <= NMRS_df_3['Visit_ART']) 
                            # & (NMRS_df_3.LastPickupDate >= NMRS_df_3['current_qtr_start']) 
                            & (NMRS_df_3['TI'] != 'Transfer in')
                            ]
            value_new = ['Yes']
            NMRS_df_3['TX_NEW'] = np.select(condition_new, value_new, default='')

            # TX_NEW with CD4
            condition_new2 = [(NMRS_df_3['TX_NEW'] == 'Yes') 
                            & (NMRS_df_3['Last_CD4_Date'] >= NMRS_df_3['current_qtr_start'])
                            & (NMRS_df_3['Last_CD4_Date'] <= NMRS_df_3['Visit_ART']) 
                            & (NMRS_df_3['Last_CD4'] < 200)
                            & (NMRS_df_3['Last_CD4'].notnull())
                            & (NMRS_df_3['CurrentAge'] >= 5)
                            ]
            value_new2 = ['Yes']
            NMRS_df_3['CD4_lessthan_200'] = np.select(condition_new2, value_new2, default='')

            condition_new3 = [(NMRS_df_3['TX_NEW'] == 'Yes') 
                            & (NMRS_df_3['Last_CD4_Date'] >= NMRS_df_3['current_qtr_start'])
                            & (NMRS_df_3['Last_CD4_Date'] <= NMRS_df_3['Visit_ART']) 
                            & (NMRS_df_3['Last_CD4'] >= 200)
                            & (NMRS_df_3['Last_CD4'].notnull())
                            & (NMRS_df_3['CurrentAge'] >= 5)
                            ]
            value_new3 = ['Yes']
            NMRS_df_3['CD4_grthan_200'] = np.select(condition_new3, value_new3, default='')

            condition_new4 = [(NMRS_df_3['TX_NEW'] == 'Yes') & (NMRS_df_3['Last_CD4_Date'].isna()) & (NMRS_df_3['Last_CD4'].isna()),
                            (NMRS_df_3['TX_NEW'] == 'Yes') & (NMRS_df_3['Last_CD4_Date'] >= NMRS_df_3['current_qtr_start']) &
                            (NMRS_df_3['Last_CD4_Date'] <= NMRS_df_3['Visit_ART']) & (NMRS_df_3['Last_CD4'].notnull()) & 
                            (NMRS_df_3['CurrentAge'] < 5)
                            ]
            value_new4 = ['Yes', 'Yes']
            NMRS_df_3['unknown_CD4'] = np.select(condition_new4, value_new4, default='')

            #VL COVERAGE
            condition_vl = [(NMRS_df_3['ART_Duration'] >= 180) & (NMRS_df_3['CurrentARTStatus_28Days'] == 'Active')
                        # & (NMRS_df_3['TX_RTT_Outcome'] == '')
                        ]

            value_vl = ['Yes']
            NMRS_df_3['Eligible_for_VL'] = np.select(condition_vl, value_vl, default='')

            # For VL of current Qtr
            condition_vl2 = [(NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['CurrentVL'] != '')
                            & (NMRS_df_3['DateOfCurrentVL'] >= NMRS_df_3['vl_coverage_start']) 
                            & (NMRS_df_3['DateOfCurrentVL'] <= NMRS_df_3['Visit_ART'])]
            value_vl2 = [NMRS_df_3['CurrentVL']]
            NMRS_df_3['TX_PVLS_D'] = np.select(condition_vl2, value_vl2, default='')

            # To investigate reportable VL result without ARTStartDate
            investigate_vl_result_no_art_start = NMRS_df_3[(NMRS_df_3['CurrentARTStatus_28Days'] == 'Active') & (NMRS_df_3['CurrentVL'] != '')
                            & (NMRS_df_3['DateOfCurrentVL'] >= NMRS_df_3['vl_coverage_start']) 
                            & (NMRS_df_3['DateOfCurrentVL'] <= NMRS_df_3['Visit_ART'])
                            & (NMRS_df_3['ARTStartDate'].isna())]            

            condition_vl3 = [(NMRS_df_3['TX_PVLS_D'] != '') & (NMRS_df_3['CurrentVL'] < 1000)]
            value_vl3 = [NMRS_df_3['TX_PVLS_D']]
            NMRS_df_3['TX_PVLS_N'] = np.select(condition_vl3, value_vl3, default='')

            condition_vl4 = [(NMRS_df_3['TX_PVLS_D'] != '') & (NMRS_df_3['CurrentVL'] < 50)]
            value_vl4 = [NMRS_df_3['TX_PVLS_D']]
            NMRS_df_3['Undetected_VL'] = np.select(condition_vl4, value_vl4, default=float('NaN'))

            #PBS TX_CURR
            cond_pbs = [(NMRS_df_3['CurrentARTStatus_28Days'] == 'Active') & (NMRS_df_3['Biometrics_Captured'].notnull())]
            value_pbs = ['Yes']
            NMRS_df_3['PBS_curr'] = np.select(cond_pbs, value_pbs, default='')

            condition_vl_uptk1 = [(NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['DateOfCurrentVL'].isna())
                        & (NMRS_df_3['Last_VL_Sample_Date'].isna()),
                        (NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['DateOfCurrentVL'].isna())
                        & (NMRS_df_3['Last_VL_Sample_Date'] < NMRS_df_3['vl_coverage_start']),
                        (NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['Last_VL_Sample_Date'].isna())
                        & (NMRS_df_3['DateOfCurrentVL'] < NMRS_df_3['vl_coverage_start']),
                        (NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['DateOfCurrentVL'] < NMRS_df_3['vl_coverage_start'])
                        & (NMRS_df_3['Last_VL_Sample_Date'] < NMRS_df_3['vl_coverage_start'])
                        ]
            value_vl_uptk1 = ['Yes','Yes','Yes','Yes']
            NMRS_df_3['VL_Eligible_Not_Bled'] = np.select(condition_vl_uptk1, value_vl_uptk1, default='') 

            condition_vl_uptk2 = [(NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['DateOfCurrentVL'] < NMRS_df_3['vl_coverage_start']) 
                        & (NMRS_df_3['Last_VL_Sample_Date'] !='') & (NMRS_df_3['Last_VL_Sample_Date'] >= NMRS_df_3['vl_coverage_start']) 
                        & (NMRS_df_3['Last_VL_Sample_Date'] <= NMRS_df_3['Visit_ART']),
                        (NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['DateOfCurrentVL'].isna()) & (NMRS_df_3['Last_VL_Sample_Date'] !='') 
                        & (NMRS_df_3['Last_VL_Sample_Date'] >= NMRS_df_3['vl_coverage_start']) 
                        & (NMRS_df_3['Last_VL_Sample_Date'] <= NMRS_df_3['Visit_ART'])]                                                       
            value_vl_uptk2 = ['Yes', 'Yes']
            NMRS_df_3['VL_Awaiting_Result'] = np.select(condition_vl_uptk2, value_vl_uptk2, default='')

            condition_vl5 = [(NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['Last_VL_Sample_Date'] >= NMRS_df_3['vl_coverage_start']) 
                    & (NMRS_df_3['Last_VL_Sample_Date'] <= NMRS_df_3['current_qtr_end']),
                    
                    (NMRS_df_3['Eligible_for_VL'] == 'Yes') & (NMRS_df_3['DateOfCurrentVL'] >= NMRS_df_3['vl_coverage_start']) 
                    & (NMRS_df_3['DateOfCurrentVL'] <= NMRS_df_3['current_qtr_end']) & ((NMRS_df_3['Last_VL_Sample_Date'] < NMRS_df_3['vl_coverage_start']) 
                    | (NMRS_df_3['Last_VL_Sample_Date'].isna())) 
                    
                    ]
            value_vl5 = ['Yes','Yes']
            NMRS_df_3['VL_sample_taken_in_1_year'] = np.select(condition_vl5, value_vl5, default='')

            #Calculate date difference (How long a client has being on ART before TX_ML)
            date_diff4 = NMRS_df_3.LastPickupDate - NMRS_df_3.ARTStartDate
            NMRS_df_3['date_diff4'] = date_diff4

            #Convert date difference into days
            NMRS_df_3['TX_ML_ART_Duration'] = NMRS_df_3 ['date_diff4'] / np.timedelta64(1,'D')

            condition_ml = [(NMRS_df_3['RTTStatus'] == 'Active') & (NMRS_df_3['CurrentARTStatus_28Days'] != 'Active'),
                            (NMRS_df_3['TX_NEW'] == 'Yes') & (NMRS_df_3['CurrentARTStatus_28Days'] != 'Active'), #to factor in those who newly initiate in this reporting period
                            (NMRS_df_3.LastPickupDate >= NMRS_df_3['current_qtr_start']) & (NMRS_df_3.LastPickupDate <= NMRS_df_3['Visit_ART'])
                            & (NMRS_df_3['CurrentARTStatus_28Days'] != 'Active')] #those who return to care or restart in current reporting period
            value_ml = ['Yes','Yes','Yes']
            NMRS_df_3['TX_ML'] = np.select(condition_ml, value_ml, default='')

            condition_ml2 = [(NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3['CurrentARTStatus_28Days'] == 'Stopped'),
                            (NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3['CurrentARTStatus_28Days'] == 'Transferred Out'),
                            (NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3['CurrentARTStatus_28Days'] == 'Dead'),
                            (NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3['CurrentARTStatus_28Days'] == 'In-Active') 
                            & (NMRS_df_3['TX_ML_ART_Duration'] < 90),
                            (NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3['CurrentARTStatus_28Days'] == 'In-Active') 
                            & (NMRS_df_3['TX_ML_ART_Duration'] >= 90) & (NMRS_df_3['TX_ML_ART_Duration'] < 180),
                            (NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3['CurrentARTStatus_28Days'] == 'In-Active') 
                            & (NMRS_df_3['TX_ML_ART_Duration'] >= 180)]
            value_ml2 = ['Refused (stopped) treatment','Transferred Out','Died','<3 months on treatment, IIT',
                        '3-5 months on treatment, IIT','6 months+ on treatment, IIT']
            NMRS_df_3['TX_ML_Outcome'] = np.select(condition_ml2, value_ml2, default='')

            condition_pbf = [(NMRS_df_3['PregStatus'] == 'Pregnant'),
                            (NMRS_df_3['PregStatus'] == 'Breastfeeding')]
            value_pbf = ['Yes','Yes']
            NMRS_df_3['PregnancyStatus'] = np.select(condition_pbf, value_pbf, default='')
            
            NMRS_df_3['ExpectedPickupCal28'] = NMRS_df_3.ExpectedPickupCal28.dt.strftime("%d %b %Y")
            
            # To get the IIT DATE
            condition_ml3 = [(NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3.CurrentARTStatus_28Days=='In-Active')
                            & (NMRS_df_3['ExpectedPickupCal28'] <= NMRS_df_3['Visit_ART'])]
            value_ml3 = [NMRS_df_3['ExpectedPickupCal28']]
            NMRS_df_3['IIT_Date' ]= np.select(condition_ml3, value_ml3, default='')

            condition_ml4 = [(NMRS_df_3['TX_ML_Outcome'] == '<3 months on treatment, IIT')
                            | (NMRS_df_3['TX_ML_Outcome'] == '3-5 months on treatment, IIT') 
                            | (NMRS_df_3['TX_ML_Outcome'] == '6 months+ on treatment, IIT')]
            value_ml4 = ['Yes']
            NMRS_df_3['TX_ML_IIT'] = np.select(condition_ml4, value_ml4, default='')

            #change IIT_Date object dtypes to datetime
            NMRS_df_3["IIT_Date"]= pd.to_datetime(NMRS_df_3["IIT_Date"], dayfirst=True, errors='coerce')

            # To obtain IIT dates in the Futre
            condition_ml3b = [(NMRS_df_3['TX_ML'] == 'Yes') & (NMRS_df_3.CurrentARTStatus_28Days=='In-Active')
                            & (NMRS_df_3['ExpectedPickupCal28'] > NMRS_df_3['current_qtr_end'])]
            value_ml3b = [NMRS_df_3['ExpectedPickupCal28']]
            NMRS_df_3['Future_IIT_Date' ]= np.select(condition_ml3b, value_ml3b, default='')

            investigate_IIT=NMRS_df_3[NMRS_df_3.Future_IIT_Date != '']                    

            NMRS_df_3['FalseTX_MLOutcome'] = np.where(
                (NMRS_df_3['TX_ML'] == 'Yes') &
                (NMRS_df_3['CurrentARTStatus_28Days'].str.contains("Stopped|Transferred Out|Dead", na=False)) &
                (NMRS_df_3['Visit_ART'] > NMRS_df_3['Date_of_Termination']),'Yes','')
            
            FalseTX_MLOutcome=NMRS_df_3[NMRS_df_3.FalseTX_MLOutcome != '']

            #/* PMTCT */
            condition_pbfw = [(NMRS_df_3['CurrentARTStatus_28Days'] =='Active') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregnancyStatus'] == 'Yes')]
            value_pbfw = ['Yes']
            NMRS_df_3['PMTCT_Curr'] = np.select(condition_pbfw, value_pbfw, default='')

            condition_pbfw2 = [(NMRS_df_3['Eligible_for_VL'] =='Yes') & (NMRS_df_3['CurrentAge'] >=10) 
                            & (NMRS_df_3['Sex'] == 'Female') & (NMRS_df_3['PregnancyStatus'] == 'Yes')]
            value_pbfw2 = ['True']
            NMRS_df_3['PMTCT_VL_Eligible'] = np.select(condition_pbfw2, value_pbfw2, default='')

            condition_pbfw3 = [(NMRS_df_3['TX_PVLS_D'] !='') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregnancyStatus'] == 'Yes')]
            value_pbfw3 = ['True']
            NMRS_df_3['PMTCT_VL_PVLS_D'] = np.select(condition_pbfw3, value_pbfw3, default='')

            condition_pbfw3 = [(NMRS_df_3['TX_PVLS_N'] !='') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregnancyStatus'] == 'Yes')]
            value_pbfw3 = ['True']
            NMRS_df_3['PMTCT_VL_PVLS_N'] = np.select(condition_pbfw3, value_pbfw3, default='')


            # Pregnant Women 
            condition_pbfw_ = [(NMRS_df_3['CurrentARTStatus_28Days'] =='Active') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Pregnant')]
            value_pbfw_ = ['True']
            NMRS_df_3['PW_Curr'] = np.select(condition_pbfw_, value_pbfw_, default='')

            condition_pbfw_2 = [(NMRS_df_3['Eligible_for_VL'] =='Yes') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Pregnant')]
            value_pbfw_2 = ['True']
            NMRS_df_3['PW_VL_Eligible'] = np.select(condition_pbfw_2, value_pbfw_2, default='')

            condition_pbfw_3 = [(NMRS_df_3['TX_PVLS_D'] !='') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Pregnant')]
            value_pbfw_3 = ['True']
            NMRS_df_3['PW_VL_PVLS_D'] = np.select(condition_pbfw_3, value_pbfw_3, default='')

            condition_pbfw_3 = [(NMRS_df_3['TX_PVLS_N'] !='') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Pregnant')]
            value_pbfw_3 = ['True']
            NMRS_df_3['PW_VL_PVLS_N'] = np.select(condition_pbfw_3, value_pbfw_3, default='')


            #/* Breastfeeding Women */
            condition_pbfw_ = [(NMRS_df_3['CurrentARTStatus_28Days'] =='Active') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Breastfeeding')]
            value_pbfw_ = ['True']
            NMRS_df_3['BFW_Curr'] = np.select(condition_pbfw_, value_pbfw_, default='')

            condition_pbfw_2 = [(NMRS_df_3['Eligible_for_VL'] =='Yes') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Breastfeeding')]
            value_pbfw_2 = ['True']
            NMRS_df_3['BFW_VL_Eligible'] = np.select(condition_pbfw_2, value_pbfw_2, default='')

            condition_pbfw_3 = [(NMRS_df_3['TX_PVLS_D'] !='') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Breastfeeding')]
            value_pbfw_3 = ['True']
            NMRS_df_3['BFW_VL_PVLS_D'] = np.select(condition_pbfw_3, value_pbfw_3, default='')

            condition_pbfw_3 = [(NMRS_df_3['TX_PVLS_N'] !='') & (NMRS_df_3['CurrentAge'] >=10) & (NMRS_df_3['Sex'] == 'Female') 
                            & (NMRS_df_3['PregStatus'] == 'Breastfeeding')]
            value_pbfw_3 = ['True']
            NMRS_df_3['BFW_VL_PVLS_N'] = np.select(condition_pbfw_3, value_pbfw_3, default='')

            # Create Facility Summary Table
            group_cols = ['IP', 'State', 'SurgeCommand', 'LGA', 'DATIMCode', 'FacilityName']

            # Internal data (Initialize with None or empty DataFrame)
            Curr_FY = pd.DataFrame()    
            Curr_FY_VL_Awaiting_Result = pd.DataFrame()
            Curr_FY_VL_Eligible_Not_Bled = pd.DataFrame()
            Curr_FY_TX_ML_IIT = pd.DataFrame()
            Fac_Summary_Curr = pd.DataFrame() 
            Fac_summary_vlc = pd.DataFrame()
            Curr_FY_TX_NEW = pd.DataFrame()
            Curr_FY_PMTCT_Curr = pd.DataFrame()     
            Curr_FY_TX_RTT = pd.DataFrame()
            State_Summary = pd.DataFrame()
            State_summary_vlc = pd.DataFrame()
            IP_Summary = pd.DataFrame()
            IP_AgeGroup_Summary = pd.DataFrame()
            State_AgeGroup_Summary = pd.DataFrame()
            # For Error Log
            investigate_IIT = pd.DataFrame()
            FalseTX_MLOutcome = pd.DataFrame()
            art_start_pickup = pd.DataFrame()
            investigate_vl_result_no_art_start = pd.DataFrame()
            investigate_refill = pd.DataFrame()
            

            Fac_Summary_Curr = (NMRS_df_3.groupby(group_cols, as_index=False).apply(lambda x: pd.Series({
                'TX_CURR':x.loc[x.CurrentARTStatus_28Days=='Active'].shape[0],
                'PBS_CURR':x.loc[x.PBS_curr=='Yes'].shape[0],
                'TX_NEW':x.loc[x.TX_NEW=='Yes'].shape[0],  
                'Eligible for VL':x.loc[x.Eligible_for_VL=='Yes'].shape[0],
                'VL sample taken in 1 year':x.loc[x.VL_sample_taken_in_1_year=='Yes'].shape[0],
                'TX_PVLS (D)':x.loc[x.TX_PVLS_D !='']['TX_PVLS_D'].count(),
                'TX_PVLS (N)':x.loc[x.TX_PVLS_N !=''].shape[0],
                'Undetected VL <50':x.loc[x.Undetected_VL !='']['Undetected_VL'].count(),
                'VL Eligible Not Bled':x.loc[x.VL_Eligible_Not_Bled=='Yes'].shape[0],
                'VL Awaiting Result':x.loc[x.VL_Awaiting_Result=='Yes'].shape[0],  
                'TX_RTT':x.loc[x.TX_RTT=='Yes']['TX_RTT'].count(),
                'TX_RTT <3Months':x.loc[x.TX_RTT_Outcome=='RTT, <3 months IIT'].shape[0],
                'TX_RTT 3_5Mths':x.loc[x.TX_RTT_Outcome=='RTT, 3-5 months IIT'].shape[0],
                'TX_RTT 6Months+':x.loc[x.TX_RTT_Outcome=='RTT, 6 months+ IIT'].shape[0],
                'TX_ML':x.loc[x.TX_ML=='Yes'].shape[0],
                'TX_ML_IIT':x.loc[x.TX_ML_IIT=='Yes'].shape[0],
                'Stopped Treatment':x.loc[x.TX_ML_Outcome=='Refused (stopped) treatment'].shape[0],
                'Transferred Out':x.loc[x.TX_ML_Outcome=='Transferred Out'].shape[0],
                'Dead':x.loc[x.TX_ML_Outcome=='Died'].shape[0],
                'IIT <3Months_TX':x.loc[x.TX_ML_Outcome=='<3 months on treatment, IIT'].shape[0],
                'IIT 3_5Mths_TX':x.loc[x.TX_ML_Outcome=='3-5 months on treatment, IIT'].shape[0],
                'IIT 6Months+_TX':x.loc[x.TX_ML_Outcome=='6 months+ on treatment, IIT'].shape[0],
                'PMTCT TX_CURR':x.loc[x.PMTCT_Curr=='Yes'].shape[0],
                'PMTCT VL Eligible':x.loc[x.PMTCT_VL_Eligible=='True'].shape[0],
                'PMTCT TX_PVLS (D)':x.loc[x.PMTCT_VL_PVLS_D=='True'].shape[0],
                'PMTCT TX_PVLS (N)':x.loc[x.PMTCT_VL_PVLS_N=='True'].shape[0],
                'PW TX_CURR':x.loc[x.PW_Curr=='True'].shape[0],
                'PW VL Eligible':x.loc[x.PW_VL_Eligible=='True'].shape[0],
                'PW TX_PVLS (D)':x.loc[x.PW_VL_PVLS_D=='True'].shape[0],
                'PW TX_PVLS (N)':x.loc[x.PW_VL_PVLS_N=='True'].shape[0],                            
                'BFW TX_CURR':x.loc[x.BFW_Curr=='True'].shape[0],
                'BFW VL Eligible':x.loc[x.BFW_VL_Eligible=='True'].shape[0],
                'BFW TX_PVLS (D)':x.loc[x.BFW_VL_PVLS_D=='True'].shape[0],
                'BFW TX_PVLS (N)': x.loc[x.BFW_VL_PVLS_N == 'True'].shape[0]})).reset_index(drop=True)  # removes any duplicate index level 
            )           
            Fac_Summary_Curr.sort_values(by=['FacilityName', 'State'], ascending = [True, True], inplace=True)

            if params["vlc_fac_checkbox"]:
                Fac_summary_vl = (NMRS_df_3.groupby(['LGA', 'State', 'FacilityName'], as_index=False).apply(lambda x: pd.Series({
                    'TX_CURR':x.loc[x.CurrentARTStatus_28Days=='Active'].shape[0],
                    'Eligible for VL':x.loc[x.Eligible_for_VL=='Yes'].shape[0],
                    'VL sample taken in 1 year':x.loc[x.VL_sample_taken_in_1_year=='Yes'].shape[0],
                    'TX_PVLS (D)':x.loc[x.TX_PVLS_D !='']['TX_PVLS_D'].count(),
                    'VL Eligible Not Bled':x.loc[x.VL_Eligible_Not_Bled=='Yes'].shape[0],
                    'VL Awaiting Result':x.loc[x.VL_Awaiting_Result=='Yes'].shape[0],
                    'TX_PVLS (N)':x.loc[x.TX_PVLS_N !=''].shape[0],
                    'Undetected VL <50':x.loc[x.Undetected_VL !='']['Undetected_VL'].count()})).reset_index(drop=True)  # removes any duplicate index level 
                )

                Fac_summary_vlb=Fac_summary_vl.rename(
                    columns = {'FacilityName':'Facility','TX_CURR':'TX_CURR (a)','Eligible for VL':'Eligible for VL (b)', 
                                'VL sample taken in 1 year':'VL Samples Taken in 1 year (c)', 'TX_PVLS (D)':'TX_PVLS (D) (d)', 
                                'VL Awaiting Result':'VL Awaiting Results (e)', 'VL Eligible Not Bled':'VL Eligible Not Bled (f)',
                                'TX_PVLS (N)':'TX_PVLS (N) (g)', 'Undetected VL <50':'Undetected VL <50 (h)'
                                })

                Fac_summary_vlb['% VL Coverage =(d/b)*100'] = np.round((Fac_summary_vlb['TX_PVLS (D) (d)'] / 
                                                                                    Fac_summary_vlb['Eligible for VL (b)']), decimals=2)

                Fac_summary_vlb['% Suppression =(g/d)*100'] = np.round((Fac_summary_vlb['TX_PVLS (N) (g)'] / 
                                                                                    Fac_summary_vlb['TX_PVLS (D) (d)']), decimals=2)

                Fac_summary_vlb['% Undetected =(h/d)*100'] = np.round((Fac_summary_vlb['Undetected VL <50 (h)'] / 
                                                                                    Fac_summary_vlb['TX_PVLS (D) (d)']), decimals=2)

                Fac_summary_vlb.loc[:, 'Projected VL Results =(d+e)'] = Fac_summary_vlb['TX_PVLS (D) (d)'] + Fac_summary_vlb['VL Awaiting Results (e)']

                Fac_summary_vlb['% Projected VL Coverage =(d+e)/b'] = np.round((Fac_summary_vlb['Projected VL Results =(d+e)'] / 
                                                                                    Fac_summary_vlb['Eligible for VL (b)']), decimals=2)

                Fac_summary_vlb['% Sample Collection =(c/b)*100'] = np.round((Fac_summary_vlb['VL Samples Taken in 1 year (c)'] / 
                                                                                    Fac_summary_vlb['Eligible for VL (b)']), decimals=2)
                # Reorder the columns
                Fac_summary_vlc = Fac_summary_vlb[['LGA', 'State','Facility', 'TX_CURR (a)', 'Eligible for VL (b)', 'VL Samples Taken in 1 year (c)', 
                                                '% Sample Collection =(c/b)*100', 'TX_PVLS (D) (d)', 
                                                '% VL Coverage =(d/b)*100', 'VL Awaiting Results (e)', 'VL Eligible Not Bled (f)', 'TX_PVLS (N) (g)', 
                                                '% Suppression =(g/d)*100', 'Projected VL Results =(d+e)', '% Projected VL Coverage =(d+e)/b',
                                                'Undetected VL <50 (h)', '% Undetected =(h/d)*100']]      
 
            if params["state_sum_checkbox"]:                                 
                State_Summary = (NMRS_df_3.groupby(['State'], as_index=False).apply(lambda x: pd.Series({
                    'TX_CURR':x.loc[x.CurrentARTStatus_28Days=='Active'].shape[0],
                    'PBS_CURR':x.loc[x.PBS_curr=='Yes'].shape[0],
                    'TX_NEW':x.loc[x.TX_NEW=='Yes'].shape[0],  
                    'Eligible for VL':x.loc[x.Eligible_for_VL=='Yes'].shape[0],
                    'VL sample taken in 1 year':x.loc[x.VL_sample_taken_in_1_year=='Yes'].shape[0],
                    'TX_PVLS (D)':x.loc[x.TX_PVLS_D !='']['TX_PVLS_D'].count(),
                    'TX_PVLS (N)':x.loc[x.TX_PVLS_N !=''].shape[0],
                    'Undetected VL <50':x.loc[x.Undetected_VL !='']['Undetected_VL'].count(),
                    'VL Eligible Not Bled':x.loc[x.VL_Eligible_Not_Bled=='Yes'].shape[0],
                    'VL Awaiting Result':x.loc[x.VL_Awaiting_Result=='Yes'].shape[0],  
                    'TX_RTT':x.loc[x.TX_RTT=='Yes']['TX_RTT'].count(),
                    'TX_RTT <3Months':x.loc[x.TX_RTT_Outcome=='RTT, <3 months IIT'].shape[0],
                    'TX_RTT 3_5Mths':x.loc[x.TX_RTT_Outcome=='RTT, 3-5 months IIT'].shape[0],
                    'TX_RTT 6Months+':x.loc[x.TX_RTT_Outcome=='RTT, 6 months+ IIT'].shape[0],
                    'TX_ML':x.loc[x.TX_ML=='Yes'].shape[0],
                    'TX_ML_IIT':x.loc[x.TX_ML_IIT=='Yes'].shape[0],
                    'Stopped Treatment':x.loc[x.TX_ML_Outcome=='Refused (stopped) treatment'].shape[0],
                    'Transferred Out':x.loc[x.TX_ML_Outcome=='Transferred Out'].shape[0],
                    'Dead':x.loc[x.TX_ML_Outcome=='Died'].shape[0],
                    'IIT <3Months_TX':x.loc[x.TX_ML_Outcome=='<3 months on treatment, IIT'].shape[0],
                    'IIT 3_5Mths_TX':x.loc[x.TX_ML_Outcome=='3-5 months on treatment, IIT'].shape[0],
                    'IIT 6Months+_TX':x.loc[x.TX_ML_Outcome=='6 months+ on treatment, IIT'].shape[0],
                    'PMTCT TX_CURR':x.loc[x.PMTCT_Curr=='Yes'].shape[0],
                    'PMTCT VL Eligible':x.loc[x.PMTCT_VL_Eligible=='True'].shape[0],
                    'PMTCT TX_PVLS (D)':x.loc[x.PMTCT_VL_PVLS_D=='True'].shape[0],
                    'PMTCT TX_PVLS (N)':x.loc[x.PMTCT_VL_PVLS_N=='True'].shape[0],
                    'PW TX_CURR':x.loc[x.PW_Curr=='True'].shape[0],
                    'PW VL Eligible':x.loc[x.PW_VL_Eligible=='True'].shape[0],
                    'PW TX_PVLS (D)':x.loc[x.PW_VL_PVLS_D=='True'].shape[0],
                    'PW TX_PVLS (N)':x.loc[x.PW_VL_PVLS_N=='True'].shape[0],                            
                    'BFW TX_CURR':x.loc[x.BFW_Curr=='True'].shape[0],
                    'BFW VL Eligible':x.loc[x.BFW_VL_Eligible=='True'].shape[0],
                    'BFW TX_PVLS (D)':x.loc[x.BFW_VL_PVLS_D=='True'].shape[0],
                    'BFW TX_PVLS (N)': x.loc[x.BFW_VL_PVLS_N == 'True'].shape[0]})).reset_index(drop=True)  # removes any duplicate index level 
                )

            if params["vlc_state_checkbox"]: 
                State_summary_vl = (NMRS_df_3.groupby(['State'], as_index=False).apply(lambda x: pd.Series({
                    'TX_CURR':x.loc[x.CurrentARTStatus_28Days=='Active'].shape[0],
                    'Eligible for VL':x.loc[x.Eligible_for_VL=='Yes'].shape[0],
                    'VL sample taken in 1 year':x.loc[x.VL_sample_taken_in_1_year=='Yes'].shape[0],
                    'TX_PVLS (D)':x.loc[x.TX_PVLS_D !='']['TX_PVLS_D'].count(),
                    'VL Eligible Not Bled':x.loc[x.VL_Eligible_Not_Bled=='Yes'].shape[0],
                    'VL Awaiting Result':x.loc[x.VL_Awaiting_Result=='Yes'].shape[0],
                    'TX_PVLS (N)':x.loc[x.TX_PVLS_N !=''].shape[0],
                    'Undetected VL <50':x.loc[x.Undetected_VL !='']['Undetected_VL'].count()})).reset_index(drop=True)  # removes any duplicate index level 
                )

                State_summary_vlb=State_summary_vl.rename(
                    columns = {'TX_CURR':'TX_CURR (a)','Eligible for VL':'Eligible for VL (b)', 
                                'VL sample taken in 1 year':'VL Samples Taken in 1 year (c)', 'TX_PVLS (D)':'TX_PVLS (D) (d)', 
                                'VL Awaiting Result':'VL Awaiting Results (e)', 'VL Eligible Not Bled':'VL Eligible Not Bled (f)',
                                'TX_PVLS (N)':'TX_PVLS (N) (g)', 'Undetected VL <50':'Undetected VL <50 (h)'
                                })

                State_summary_vlb['% VL Coverage =(d/b)*100'] = np.round((State_summary_vlb['TX_PVLS (D) (d)'] / 
                                                                                    State_summary_vlb['Eligible for VL (b)']), decimals=2)

                State_summary_vlb['% Suppression =(g/d)*100'] = np.round((State_summary_vlb['TX_PVLS (N) (g)'] / 
                                                                                    State_summary_vlb['TX_PVLS (D) (d)']), decimals=2)

                State_summary_vlb['% Undetected =(h/d)*100'] = np.round((State_summary_vlb['Undetected VL <50 (h)'] / 
                                                                                    State_summary_vlb['TX_PVLS (D) (d)']), decimals=2)

                State_summary_vlb.loc[:, 'Projected VL Results =(d+e)'] = State_summary_vlb['TX_PVLS (D) (d)'] + State_summary_vlb['VL Awaiting Results (e)']

                State_summary_vlb['% Projected VL Coverage =(d+e)/b'] = np.round((State_summary_vlb['Projected VL Results =(d+e)'] / 
                                                                                    State_summary_vlb['Eligible for VL (b)']), decimals=2)

                State_summary_vlb['% Sample Collection =(c/b)*100'] = np.round((State_summary_vlb['VL Samples Taken in 1 year (c)'] / 
                                                                                    State_summary_vlb['Eligible for VL (b)']), decimals=2)
                # Reorder the columns
                State_summary_vlc = State_summary_vlb[['State', 'TX_CURR (a)', 'Eligible for VL (b)', 'VL Samples Taken in 1 year (c)', 
                                                '% Sample Collection =(c/b)*100', 'TX_PVLS (D) (d)', 
                                                '% VL Coverage =(d/b)*100', 'VL Awaiting Results (e)', 'VL Eligible Not Bled (f)', 'TX_PVLS (N) (g)', 
                                                '% Suppression =(g/d)*100', 'Projected VL Results =(d+e)', '% Projected VL Coverage =(d+e)/b',
                                                'Undetected VL <50 (h)', '% Undetected =(h/d)*100']]      

            def add_cihp_total_row(df):
                numeric_cols = df.select_dtypes(include=[np.number]).columns
                total_row = df[numeric_cols].sum(numeric_only=True)
                # Calculate derived percentages manually
                total_row_dict = total_row.to_dict()
                try:
                    total_row_dict['% VL Coverage =(d/b)*100'] = np.round(total_row_dict['TX_PVLS (D) (d)'] / total_row_dict['Eligible for VL (b)'], 2)
                    total_row_dict['% Suppression =(g/d)*100'] = np.round(total_row_dict['TX_PVLS (N) (g)'] / total_row_dict['TX_PVLS (D) (d)'], 2)
                    total_row_dict['% Undetected =(h/d)*100'] = np.round(total_row_dict['Undetected VL <50 (h)'] / total_row_dict['TX_PVLS (D) (d)'], 2)
                    total_row_dict['% Projected VL Coverage =(d+e)/b'] = np.round(total_row_dict['Projected VL Results =(d+e)'] / total_row_dict['Eligible for VL (b)'], 2)
                    total_row_dict['% Sample Collection =(c/b)*100'] = np.round(total_row_dict['VL Samples Taken in 1 year (c)'] / total_row_dict['Eligible for VL (b)'], 2)
                except ZeroDivisionError:
                    pass

                total_row_dict['State'] = 'CIHP'
                return pd.concat([df, pd.DataFrame([total_row_dict])], ignore_index=True)                                                
 
            if params["ip_sum_checkbox"]:
                IP_Summary = (NMRS_df_3.groupby(['IP'], as_index=False).apply(lambda x: pd.Series({
                    'TX_CURR':x.loc[x.CurrentARTStatus_28Days=='Active'].shape[0],
                    'PBS_CURR':x.loc[x.PBS_curr=='Yes'].shape[0],
                    'TX_NEW':x.loc[x.TX_NEW=='Yes'].shape[0],  
                    'Eligible for VL':x.loc[x.Eligible_for_VL=='Yes'].shape[0],
                    'VL sample taken in 1 year':x.loc[x.VL_sample_taken_in_1_year=='Yes'].shape[0],
                    'TX_PVLS (D)':x.loc[x.TX_PVLS_D !='']['TX_PVLS_D'].count(),
                    'TX_PVLS (N)':x.loc[x.TX_PVLS_N !=''].shape[0],
                    'Undetected VL <50':x.loc[x.Undetected_VL !='']['Undetected_VL'].count(),
                    'VL Eligible Not Bled':x.loc[x.VL_Eligible_Not_Bled=='Yes'].shape[0],
                    'VL Awaiting Result':x.loc[x.VL_Awaiting_Result=='Yes'].shape[0],  
                    'TX_RTT':x.loc[x.TX_RTT=='Yes']['TX_RTT'].count(),
                    'TX_RTT <3Months':x.loc[x.TX_RTT_Outcome=='RTT, <3 months IIT'].shape[0],
                    'TX_RTT 3_5Mths':x.loc[x.TX_RTT_Outcome=='RTT, 3-5 months IIT'].shape[0],
                    'TX_RTT 6Months+':x.loc[x.TX_RTT_Outcome=='RTT, 6 months+ IIT'].shape[0],
                    'TX_ML':x.loc[x.TX_ML=='Yes'].shape[0],
                    'TX_ML_IIT':x.loc[x.TX_ML_IIT=='Yes'].shape[0],
                    'Stopped Treatment':x.loc[x.TX_ML_Outcome=='Refused (stopped) treatment'].shape[0],
                    'Transferred Out':x.loc[x.TX_ML_Outcome=='Transferred Out'].shape[0],
                    'Dead':x.loc[x.TX_ML_Outcome=='Died'].shape[0],
                    'IIT <3Months_TX':x.loc[x.TX_ML_Outcome=='<3 months on treatment, IIT'].shape[0],
                    'IIT 3_5Mths_TX':x.loc[x.TX_ML_Outcome=='3-5 months on treatment, IIT'].shape[0],
                    'IIT 6Months+_TX':x.loc[x.TX_ML_Outcome=='6 months+ on treatment, IIT'].shape[0],
                    'PMTCT TX_CURR':x.loc[x.PMTCT_Curr=='Yes'].shape[0],
                    'PMTCT VL Eligible':x.loc[x.PMTCT_VL_Eligible=='True'].shape[0],
                    'PMTCT TX_PVLS (D)':x.loc[x.PMTCT_VL_PVLS_D=='True'].shape[0],
                    'PMTCT TX_PVLS (N)':x.loc[x.PMTCT_VL_PVLS_N=='True'].shape[0],
                    'PW TX_CURR':x.loc[x.PW_Curr=='True'].shape[0],
                    'PW VL Eligible':x.loc[x.PW_VL_Eligible=='True'].shape[0],
                    'PW TX_PVLS (D)':x.loc[x.PW_VL_PVLS_D=='True'].shape[0],
                    'PW TX_PVLS (N)':x.loc[x.PW_VL_PVLS_N=='True'].shape[0],                            
                    'BFW TX_CURR':x.loc[x.BFW_Curr=='True'].shape[0],
                    'BFW VL Eligible':x.loc[x.BFW_VL_Eligible=='True'].shape[0],
                    'BFW TX_PVLS (D)':x.loc[x.BFW_VL_PVLS_D=='True'].shape[0],
                    'BFW TX_PVLS (N)': x.loc[x.BFW_VL_PVLS_N == 'True'].shape[0]})).reset_index(drop=True)  # removes any duplicate index level 
                )
 
            if params["ip_age_sum_checkbox"]:
                IP_AgeGroup_Summary = (NMRS_df_3.groupby(['IP', 'AgeGroup',], as_index=False).apply(lambda x: pd.Series({
                    'TX_CURR':x.loc[x.CurrentARTStatus_28Days=='Active'].shape[0],
                    'PBS_CURR':x.loc[x.PBS_curr=='Yes'].shape[0],
                    'TX_NEW':x.loc[x.TX_NEW=='Yes'].shape[0],   
                    'Eligible for VL':x.loc[x.Eligible_for_VL=='Yes'].shape[0],
                    'VL sample taken in 1 year':x.loc[x.VL_sample_taken_in_1_year=='Yes'].shape[0],
                    'TX_PVLS (D)':x.loc[x.TX_PVLS_D !='']['TX_PVLS_D'].count(),
                    'TX_PVLS (N)':x.loc[x.TX_PVLS_N !=''].shape[0],
                    'Undetected VL <50':x.loc[x.Undetected_VL !='']['Undetected_VL'].count(),
                    'VL Eligible Not Bled':x.loc[x.VL_Eligible_Not_Bled=='Yes'].shape[0],
                    'VL Awaiting Result':x.loc[x.VL_Awaiting_Result=='Yes'].shape[0],  
                    'TX_RTT':x.loc[x.TX_RTT=='Yes']['TX_RTT'].count(),
                    'TX_RTT <3Months':x.loc[x.TX_RTT_Outcome=='RTT, <3 months IIT'].shape[0],
                    'TX_RTT 3_5Mths':x.loc[x.TX_RTT_Outcome=='RTT, 3-5 months IIT'].shape[0],
                    'TX_RTT 6Months+':x.loc[x.TX_RTT_Outcome=='RTT, 6 months+ IIT'].shape[0],
                    'TX_ML':x.loc[x.TX_ML=='Yes'].shape[0],
                    'TX_ML_IIT':x.loc[x.TX_ML_IIT=='Yes'].shape[0],
                    'Stopped Treatment':x.loc[x.TX_ML_Outcome=='Refused (stopped) treatment'].shape[0],
                    'Transferred Out':x.loc[x.TX_ML_Outcome=='Transferred Out'].shape[0],
                    'Dead':x.loc[x.TX_ML_Outcome=='Died'].shape[0],
                    'IIT <3Months_TX':x.loc[x.TX_ML_Outcome=='<3 months on treatment, IIT'].shape[0],
                    'IIT 3_5Mths_TX':x.loc[x.TX_ML_Outcome=='3-5 months on treatment, IIT'].shape[0],
                    'IIT 6Months+_TX':x.loc[x.TX_ML_Outcome=='6 months+ on treatment, IIT'].shape[0],
                    'PMTCT TX_CURR':x.loc[x.PMTCT_Curr=='Yes'].shape[0],
                    'PMTCT VL Eligible':x.loc[x.PMTCT_VL_Eligible=='True'].shape[0],
                    'PMTCT TX_PVLS (D)':x.loc[x.PMTCT_VL_PVLS_D=='True'].shape[0],
                    'PMTCT TX_PVLS (N)':x.loc[x.PMTCT_VL_PVLS_N=='True'].shape[0],
                    'PW TX_CURR':x.loc[x.PW_Curr=='True'].shape[0],
                    'PW VL Eligible':x.loc[x.PW_VL_Eligible=='True'].shape[0],
                    'PW TX_PVLS (D)':x.loc[x.PW_VL_PVLS_D=='True'].shape[0],
                    'PW TX_PVLS (N)':x.loc[x.PW_VL_PVLS_N=='True'].shape[0],                            
                    'BFW TX_CURR':x.loc[x.BFW_Curr=='True'].shape[0],
                    'BFW VL Eligible':x.loc[x.BFW_VL_Eligible=='True'].shape[0],
                    'BFW TX_PVLS (D)':x.loc[x.BFW_VL_PVLS_D=='True'].shape[0],
                    'BFW TX_PVLS (N)': x.loc[x.BFW_VL_PVLS_N == 'True'].shape[0]})).reset_index(drop=True)  # removes any duplicate index level 
                )

            if params["state_age_sum_checkbox"]: 
                State_AgeGroup_Summary = (NMRS_df_3.groupby(['State', 'AgeGroup',], as_index=False).apply(lambda x: pd.Series({
                    'TX_CURR':x.loc[x.CurrentARTStatus_28Days=='Active'].shape[0],
                    'PBS_CURR':x.loc[x.PBS_curr=='Yes'].shape[0],
                    'TX_NEW':x.loc[x.TX_NEW=='Yes'].shape[0],   
                    'Eligible for VL':x.loc[x.Eligible_for_VL=='Yes'].shape[0],
                    'VL sample taken in 1 year':x.loc[x.VL_sample_taken_in_1_year=='Yes'].shape[0],
                    'TX_PVLS (D)':x.loc[x.TX_PVLS_D !='']['TX_PVLS_D'].count(),
                    'TX_PVLS (N)':x.loc[x.TX_PVLS_N !=''].shape[0],
                    'Undetected VL <50':x.loc[x.Undetected_VL !='']['Undetected_VL'].count(),
                    'VL Eligible Not Bled':x.loc[x.VL_Eligible_Not_Bled=='Yes'].shape[0],
                    'VL Awaiting Result':x.loc[x.VL_Awaiting_Result=='Yes'].shape[0],  
                    'TX_RTT':x.loc[x.TX_RTT=='Yes']['TX_RTT'].count(),
                    'TX_RTT <3Months':x.loc[x.TX_RTT_Outcome=='RTT, <3 months IIT'].shape[0],
                    'TX_RTT 3_5Mths':x.loc[x.TX_RTT_Outcome=='RTT, 3-5 months IIT'].shape[0],
                    'TX_RTT 6Months+':x.loc[x.TX_RTT_Outcome=='RTT, 6 months+ IIT'].shape[0],
                    'TX_ML':x.loc[x.TX_ML=='Yes'].shape[0],
                    'TX_ML_IIT':x.loc[x.TX_ML_IIT=='Yes'].shape[0],
                    'Stopped Treatment':x.loc[x.TX_ML_Outcome=='Refused (stopped) treatment'].shape[0],
                    'Transferred Out':x.loc[x.TX_ML_Outcome=='Transferred Out'].shape[0],
                    'Dead':x.loc[x.TX_ML_Outcome=='Died'].shape[0],
                    'IIT <3Months_TX':x.loc[x.TX_ML_Outcome=='<3 months on treatment, IIT'].shape[0],
                    'IIT 3_5Mths_TX':x.loc[x.TX_ML_Outcome=='3-5 months on treatment, IIT'].shape[0],
                    'IIT 6Months+_TX':x.loc[x.TX_ML_Outcome=='6 months+ on treatment, IIT'].shape[0],
                    'PMTCT TX_CURR':x.loc[x.PMTCT_Curr=='Yes'].shape[0],
                    'PMTCT VL Eligible':x.loc[x.PMTCT_VL_Eligible=='True'].shape[0],
                    'PMTCT TX_PVLS (D)':x.loc[x.PMTCT_VL_PVLS_D=='True'].shape[0],
                    'PMTCT TX_PVLS (N)':x.loc[x.PMTCT_VL_PVLS_N=='True'].shape[0],
                    'PW TX_CURR':x.loc[x.PW_Curr=='True'].shape[0],
                    'PW VL Eligible':x.loc[x.PW_VL_Eligible=='True'].shape[0],
                    'PW TX_PVLS (D)':x.loc[x.PW_VL_PVLS_D=='True'].shape[0],
                    'PW TX_PVLS (N)':x.loc[x.PW_VL_PVLS_N=='True'].shape[0],                            
                    'BFW TX_CURR':x.loc[x.BFW_Curr=='True'].shape[0],
                    'BFW VL Eligible':x.loc[x.BFW_VL_Eligible=='True'].shape[0],
                    'BFW TX_PVLS (D)':x.loc[x.BFW_VL_PVLS_D=='True'].shape[0],
                    'BFW TX_PVLS (N)': x.loc[x.BFW_VL_PVLS_N == 'True'].shape[0]})).reset_index(drop=True)  # removes any duplicate index level 
                )

            #Keep Current Quarter Dataset
            Curr_FY = NMRS_df_3.filter([
                'IP', 'State','SurgeCommand', 'LGA', 'DATIMCode', 'FacilityName', 'Pepid_datim', 'Pepid', 'HospitalNo', 'patient_id', 'Sex', 'KP_Type', 'DOB', 
                'AgeAtStartofART', 'AgeAtStart_InMonth', 'CurrentAge', 'AgeGroup', 'AgeGroup2', 'Last_Weight', 'Last_Weight_Date', 'Date_Enrolled', 
                'ARTStartDate', 'LastPickupDate',  'NextAppmt', 'DaysOfARVRefill', 'MthsOfARVRefil', 'DueAppointment', 'PregStatus', 'PMTCT_Curr', 
                'RegLineAtStart', 'ARTRegAtStart', 'CurrentRegLine', 'CurrentARTReg','TI', 'TX_NEW', 
                'Initial_CD4_Date', 'initial_CD4', 'Last_CD4_Date', 'Last_CD4', 'CurrentARTStatus_28Days', 'PBS_curr', 'Biometrics_Captured', 
                'Recapture_Count', 'Date_Last_Recaptured', 'Facility_Transferred_To', 'DaysInterval', 'Pill_Balance', 'Next_Pickup_Date', 'TX_ML_Outcome', 
                'IIT_Date', 'TX_ML_IIT', 'Reason_for_Tracking', 'Tracking_Date', 'Reason_for_Defaulting1', 'Reason_for_Termination', 'Date_of_Termination',  
                'Eligible_for_VL', 'VL_sample_taken_in_1_year', 'CurrentVL', 'Undetected_VL', 'DateOfCurrentVL', 'ViralLoadIndication', 'Date_Result_Received', 
                'Last_VL_Sample_Date', 'VL_Eligible_Not_Bled', 'VL_Awaiting_Result', 'Last_Clinic_Visit_Date', 'Next_Clinical_Appt_Date', 'Systolic_BP', 
                'Diastolic_BP', 'Last_TB_Screening_Date', 'Last_TB_Screening_Status', 'TB_Investigations', 'Investig_Result', 'Date_TB_Investig', 
                'Eligible_For_IPT', 'Date_IPT_start', 'Outcome_of_IPT', 'Date_of_Outcome', 'LastPickup_Before_RTT', 'ARV_Refill_Before_RTT', 'TX_RTT_Outcome', 
                'Last_EAC_Session_Date', 'EAC_Session_Type', 'EAC_ARV_Plan', 'Date_VL_Before_EAC', 'VL_Before_EAC', 'Date_VL_After_EAC', 'VL_After_EAC', 'List_Parameters'
            ])
            
            # Rename TX_NEW CD4 variables
            # Curr_FY.rename(columns = {'CD4_lessthan_200':'TX_NEW CD4 <200', 'CD4_grthan_200':'TX_NEW CD4 ≥200', 'unknown_CD4':'TX_NEW Unknown CD4'}, inplace = True)
            Curr_FY.sort_values(by=['FacilityName', 'State'], ascending = [True, True], inplace=True)            

            # # Define the worksheets to be exported to MS Excel 
            if params["tx_new_checkbox"]:
                Curr_FY_TX_NEW=Curr_FY[(Curr_FY.TX_NEW =="Yes")]
  
            if params["rtt_checkbox"]:  
                Curr_FY_TX_RTT=Curr_FY[(Curr_FY.TX_RTT_Outcome !='')]
             
            if params["iit_checkbox"]:
                Curr_FY_TX_ML_IIT=Curr_FY[(Curr_FY.TX_ML_IIT =="Yes")]
             
            if params["vl_not_bled_checkbox"]:
                Curr_FY_VL_Eligible_Not_Bled=Curr_FY[(Curr_FY.VL_Eligible_Not_Bled =="Yes")]
            
            if params["vl_awaiting_checkbox"]:
                Curr_FY_VL_Awaiting_Result=Curr_FY[(Curr_FY.VL_Awaiting_Result =="Yes")]
             
            if params["pbfw_checkbox"]:
                Curr_FY_PMTCT_Curr=Curr_FY[(Curr_FY.PMTCT_Curr =="Yes")] #True        

            # results dict to send back
            result = {
                "logs": logs,
                "investigate_iit_df": investigate_IIT,
                "false_tx_ml_outcome_df": FalseTX_MLOutcome,
                "art_start_pickup_df": art_start_pickup,
                "vl_result_no_art_start_df": investigate_vl_result_no_art_start,
                "investigate_refill_df": investigate_refill,
                "ml_iit_df": Curr_FY_TX_ML_IIT,
                "vl_eligible_not_bled_df": Curr_FY_VL_Eligible_Not_Bled,
                "vl_awaiting_result_df": Curr_FY_VL_Awaiting_Result,
                "curr_fy_df": Curr_FY,
                "curr_fac_summary_df": Fac_Summary_Curr,
                "vlc_fac_summary_df": Fac_summary_vlc,
                "tx_new_df": Curr_FY_TX_NEW,
                "tx_rtt_df": Curr_FY_TX_RTT,
                "pbfw_df": Curr_FY_PMTCT_Curr,
                "state_summary_df": State_Summary,
                "vlc_state_summary_df": add_cihp_total_row(State_summary_vlc),
                "ip_summary_df": IP_Summary,
                "ip_age_sum_df": IP_AgeGroup_Summary,
                "state_age_sum_df": State_AgeGroup_Summary,
                "elapsed": (time.time() - start_time),
                "quarter": curr_quarter,
                "year": curr_year,
            }          
        
            return result 

        except Exception as e:
            return {
                "error": str(e),
                "traceback": traceback.format_exc(),
                "logs": [f"Processing error: {e}"]
            }            
