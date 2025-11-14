import streamlit as st
import pandas as pd
import requests
import time
from typing import Dict, List, Optional
import json
from datetime import datetime
import os

class ApolloEnricher:
    def __init__(self, api_key: str, rate_limits: Dict[str, int], debug_mode: bool = False, ipqs_api_key: Optional[str] = None):
        self.api_key = api_key
        self.ipqs_api_key = ipqs_api_key
        self.rate_limits = rate_limits
        self.base_url = "https://api.apollo.io/api/v1"
        self.debug_mode = debug_mode

        # Rate limiting tracking - Apollo
        self.minute_calls = []
        self.hour_calls = []
        self.day_calls = []

        # Rate limiting tracking - Clearbit (600/min)
        self.clearbit_minute_calls = []
        self.clearbit_rate_limit = 600

        # Rate limiting tracking - IPQS (varies by plan, default conservative)
        self.ipqs_minute_calls = []
        self.ipqs_rate_limit = 60  # Conservative default: 60/min

    def _check_clearbit_rate_limit(self):
        """Check if we can make a Clearbit request without exceeding rate limits"""
        now = time.time()

        # Clean old timestamps (older than 1 minute)
        self.clearbit_minute_calls = [t for t in self.clearbit_minute_calls if now - t < 60]

        # Check if we're at or near the limit (using 590 to be safe)
        if len(self.clearbit_minute_calls) >= 590:
            wait_time = 60 - (now - self.clearbit_minute_calls[0])
            return False, wait_time

        return True, 0

    def _record_clearbit_call(self):
        """Record that a Clearbit call was made"""
        now = time.time()
        self.clearbit_minute_calls.append(now)

    def _check_ipqs_rate_limit(self):
        """Check if we can make an IPQS request without exceeding rate limits"""
        now = time.time()

        # Clean old timestamps (older than 1 minute)
        self.ipqs_minute_calls = [t for t in self.ipqs_minute_calls if now - t < 60]

        # Check if we're at the limit
        if len(self.ipqs_minute_calls) >= self.ipqs_rate_limit:
            wait_time = 60 - (now - self.ipqs_minute_calls[0])
            return False, wait_time

        return True, 0

    def _record_ipqs_call(self):
        """Record that an IPQS call was made"""
        now = time.time()
        self.ipqs_minute_calls.append(now)

    def validate_email_ipqs(self, email: str) -> Dict[str, any]:
        """Validate email using IPQS API and return validation details."""
        if not email or pd.isna(email) or not self.ipqs_api_key:
            return {
                'status': 'not_validated',
                'valid': None,
                'disposable': None,
                'fraud_score': None
            }

        # Check rate limit before making request
        can_proceed, wait_time = self._check_ipqs_rate_limit()
        if not can_proceed:
            if self.debug_mode:
                st.write(f"DEBUG - IPQS rate limit reached, waiting {wait_time:.1f} seconds...")
            time.sleep(wait_time + 1)

        url = "https://ipqualityscore.com/api/json/email"
        params = {
            "key": self.ipqs_api_key,
            "email": str(email).strip(),
            "fast": "true",  # Use fast mode for quicker validation
            "timeout": "5"   # 5 second timeout
        }

        try:
            response = requests.get(url, params=params, timeout=10)
            self._record_ipqs_call()  # Record call immediately after making it

            response.raise_for_status()
            data = response.json()

            if self.debug_mode:
                st.write(f"DEBUG - IPQS validation for '{email}':", data)

            # Extract key validation details
            result = {
                'status': 'validated',
                'valid': data.get('valid', False),
                'disposable': data.get('disposable', False),
                'fraud_score': data.get('fraud_score', 0),
                'deliverability': data.get('deliverability', 'unknown'),
                'catch_all': data.get('catch_all', False),
                'leaked': data.get('leaked', False),
                'overall_score': data.get('overall_score', 0)
            }

            return result

        except Exception as e:
            if self.debug_mode:
                st.write(f"DEBUG - IPQS error for '{email}': {str(e)}")
            return {
                'status': 'validation_failed',
                'valid': None,
                'disposable': None,
                'fraud_score': None,
                'error': str(e)
            }

    def get_company_domain(self, company_name: str) -> Optional[str]:
        """Get company domain from company name using Clearbit Autocomplete API."""
        if not company_name or pd.isna(company_name):
            return None

        # Check rate limit before making request
        can_proceed, wait_time = self._check_clearbit_rate_limit()
        if not can_proceed:
            if self.debug_mode:
                st.write(f"DEBUG - Clearbit rate limit reached, waiting {wait_time:.1f} seconds...")
            time.sleep(wait_time + 1)

        url = "https://autocomplete.clearbit.com/v1/companies/suggest"
        params = {"query": str(company_name).strip()}

        try:
            response = requests.get(url, params=params, timeout=10)
            self._record_clearbit_call()  # Record call immediately after making it

            response.raise_for_status()

            results = response.json()

            if results and len(results) > 0:
                domain = results[0].get("domain")
                if self.debug_mode:
                    st.write(f"DEBUG - Clearbit found domain for '{company_name}': {domain}")
                return domain

            if self.debug_mode:
                st.write(f"DEBUG - Clearbit: No domain found for '{company_name}'")
            return None

        except Exception as e:
            if self.debug_mode:
                st.write(f"DEBUG - Clearbit error for '{company_name}': {str(e)}")
            return None
        
    def _check_rate_limits(self):
        """Check if we can make a request without exceeding rate limits"""
        now = time.time()
        
        # Clean old timestamps
        self.minute_calls = [t for t in self.minute_calls if now - t < 60]
        self.hour_calls = [t for t in self.hour_calls if now - t < 3600]
        self.day_calls = [t for t in self.day_calls if now - t < 86400]
        
        # Check limits
        if len(self.minute_calls) >= self.rate_limits['per_minute']:
            wait_time = 60 - (now - self.minute_calls[0])
            return False, wait_time
        if len(self.hour_calls) >= self.rate_limits['per_hour']:
            wait_time = 3600 - (now - self.hour_calls[0])
            return False, wait_time
        if len(self.day_calls) >= self.rate_limits['per_day']:
            wait_time = 86400 - (now - self.day_calls[0])
            return False, wait_time
            
        return True, 0
    
    def _record_call(self):
        """Record that a call was made"""
        now = time.time()
        self.minute_calls.append(now)
        self.hour_calls.append(now)
        self.day_calls.append(now)

    def enrich_domains(self, df: pd.DataFrame, column_mapping: Dict[str, str], progress_callback) -> pd.DataFrame:
        """Pre-process dataframe to enrich missing domains using Clearbit."""
        df = df.copy()

        # Add domain_source column to track where domain came from
        df['domain_source'] = ''

        # Check if we have both company_name and company_domain mappings
        company_name_col = column_mapping.get('company_name')
        company_domain_col = column_mapping.get('company_domain')

        if not company_name_col:
            if self.debug_mode:
                st.info("No company name column mapped - skipping domain enrichment")
            return df

        # Count rows that need domain enrichment
        rows_needing_enrichment = 0
        for idx, row in df.iterrows():
            has_domain = company_domain_col and pd.notna(row.get(company_domain_col)) and str(row.get(company_domain_col)).strip()
            has_company_name = pd.notna(row.get(company_name_col)) and str(row.get(company_name_col)).strip()

            if not has_domain and has_company_name:
                rows_needing_enrichment += 1
            elif has_domain:
                df.at[idx, 'domain_source'] = 'original'

        if rows_needing_enrichment == 0:
            st.info("All rows have domains - skipping Clearbit enrichment")
            return df

        st.info(f"🔍 Enriching {rows_needing_enrichment} missing domains using Clearbit...")

        enriched_count = 0
        processed = 0

        for idx, row in df.iterrows():
            has_domain = company_domain_col and pd.notna(row.get(company_domain_col)) and str(row.get(company_domain_col)).strip()
            has_company_name = pd.notna(row.get(company_name_col)) and str(row.get(company_name_col)).strip()

            if not has_domain and has_company_name:
                company_name = str(row[company_name_col]).strip()
                domain = self.get_company_domain(company_name)

                if domain:
                    # Create company_domain column if it doesn't exist
                    if not company_domain_col:
                        company_domain_col = 'company_domain'
                        column_mapping['company_domain'] = 'company_domain'

                    df.at[idx, company_domain_col] = domain
                    df.at[idx, 'domain_source'] = 'clearbit'
                    enriched_count += 1
                else:
                    df.at[idx, 'domain_source'] = 'not_found'

                processed += 1
                progress = processed / rows_needing_enrichment
                progress_callback(progress, f"Clearbit: {processed}/{rows_needing_enrichment} domains processed")

        st.success(f"✅ Clearbit enriched {enriched_count}/{rows_needing_enrichment} domains")
        return df
    
    def enrich_batch(self, people: List[Dict], retry_count: int = 0) -> List[Dict]:
        """Enrich up to 10 people at once"""
        # Check rate limits before making request
        can_proceed, wait_time = self._check_rate_limits()
        if not can_proceed:
            if self.debug_mode:
                st.write(f"DEBUG - Apollo rate limit reached, waiting {wait_time:.1f} seconds...")
            st.info(f"⏳ Rate limit reached, waiting {int(wait_time)} seconds...")
            time.sleep(wait_time + 1)

        url = f"{self.base_url}/people/bulk_match"

        headers = {
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
            "X-Api-Key": self.api_key
        }

        payload = {
            "details": people,
            "reveal_personal_emails": False,
            "reveal_phone_number": False
        }

        # Debug: Print what we're sending
        if self.debug_mode:
            st.write("DEBUG - Sending payload:", payload)

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)

            # Check for rate limit BEFORE recording the call
            if response.status_code == 429:
                if retry_count >= 3:
                    st.error(f"Rate limit exceeded after 3 retries for batch")
                    return []

                # Don't record this call since we're rate limited
                if self.debug_mode:
                    st.write(f"DEBUG - Got 429 rate limit, waiting 60 seconds (retry {retry_count + 1}/3)...")
                st.warning(f"⏳ Rate limited by Apollo, waiting 60 seconds... (retry {retry_count + 1}/3)")
                time.sleep(60)
                return self.enrich_batch(people, retry_count + 1)

            # Only record successful calls (not rate limited)
            self._record_call()

            response.raise_for_status()
            data = response.json()

            # Debug: Print the API response structure
            if self.debug_mode:
                st.write("DEBUG - API Response:", data)
                st.write("DEBUG - Response Keys:", list(data.keys()) if isinstance(data, dict) else "Not a dict")

            return data.get('matches', [])

        except requests.exceptions.RequestException as e:
            st.error(f"API Error: {str(e)}")
            if self.debug_mode:
                st.write(f"DEBUG - Response status: {response.status_code if 'response' in locals() else 'N/A'}")
                st.write(f"DEBUG - Response text: {response.text if 'response' in locals() else 'N/A'}")
            return []
    
    def process_csv(self, df: pd.DataFrame, progress_callback, column_mapping: Dict[str, str]) -> pd.DataFrame:
        """Process entire CSV with batching"""
        results = []
        total_rows = len(df)
        batch_size = 10

        # Prepare batches
        for i in range(0, total_rows, batch_size):
            batch_df = df.iloc[i:i+batch_size]

            # Prepare batch for API
            people = []
            for _, row in batch_df.iterrows():
                person = {}
                if column_mapping.get('first_name') and pd.notna(row.get(column_mapping['first_name'])):
                    person['first_name'] = str(row[column_mapping['first_name']]).strip()
                if column_mapping.get('last_name') and pd.notna(row.get(column_mapping['last_name'])):
                    person['last_name'] = str(row[column_mapping['last_name']]).strip()
                if column_mapping.get('company_domain') and pd.notna(row.get(column_mapping['company_domain'])):
                    # Try both 'domain' and 'organization_domain' for better matching
                    person['domain'] = str(row[column_mapping['company_domain']]).strip()
                people.append(person)

            # Enrich batch
            enriched = self.enrich_batch(people)

            # Merge results back
            for j, enriched_person in enumerate(enriched):
                row_index = i + j
                if row_index < total_rows:
                    # Create a clean original_row dict with ONLY the data we want to preserve
                    original_row = {}

                    # Add mapped original fields for clarity (standardized names)
                    if column_mapping.get('first_name'):
                        original_row['first_name'] = df.iloc[row_index].get(column_mapping['first_name'], '')
                    if column_mapping.get('last_name'):
                        original_row['last_name'] = df.iloc[row_index].get(column_mapping['last_name'], '')
                    if column_mapping.get('company_domain'):
                        original_row['domain'] = df.iloc[row_index].get(column_mapping['company_domain'], '')
                    if column_mapping.get('company_name'):
                        original_row['company_name'] = df.iloc[row_index].get(column_mapping['company_name'], '')

                    # Add domain source tracking
                    original_row['domain_source'] = df.iloc[row_index].get('domain_source', '')

                    # Add enriched fields (standardized field names)
                    if enriched_person:
                        # Contact Info
                        email = enriched_person.get('email', '')
                        original_row['email'] = email

                        # Validate email with IPQS if API key is provided
                        if self.ipqs_api_key and email:
                            validation_result = self.validate_email_ipqs(email)
                            # Format email_status based on validation results
                            if validation_result['status'] == 'validated':
                                if validation_result['valid']:
                                    if validation_result['disposable']:
                                        original_row['email_status'] = 'valid_disposable'
                                    elif validation_result['catch_all']:
                                        original_row['email_status'] = 'valid_catch_all'
                                    else:
                                        original_row['email_status'] = 'valid'
                                else:
                                    original_row['email_status'] = 'invalid'

                                # Add detailed validation fields
                                original_row['email_fraud_score'] = validation_result.get('fraud_score', '')
                                original_row['email_deliverability'] = validation_result.get('deliverability', '')
                                original_row['email_leaked'] = validation_result.get('leaked', '')
                            else:
                                original_row['email_status'] = validation_result['status']
                                original_row['email_fraud_score'] = ''
                                original_row['email_deliverability'] = ''
                                original_row['email_leaked'] = ''
                        else:
                            original_row['email_status'] = 'not_validated'
                            original_row['email_fraud_score'] = ''
                            original_row['email_deliverability'] = ''
                            original_row['email_leaked'] = ''

                        original_row['phone_number'] = enriched_person.get('phone_numbers', [{}])[0].get('sanitized_number', '') if enriched_person.get('phone_numbers') else ''

                        # Professional
                        original_row['title'] = enriched_person.get('title', '')
                        original_row['linkedin_url'] = enriched_person.get('linkedin_url', '')

                        # Location
                        original_row['city'] = enriched_person.get('city', '')
                        original_row['state'] = enriched_person.get('state', '')
                        original_row['country'] = enriched_person.get('country', '')

                        # Additional fields (for backwards compatibility/extra data)
                        original_row['seniority'] = enriched_person.get('seniority', '')
                        original_row['departments'] = ', '.join(enriched_person.get('departments', []))
                    else:
                        # Add empty enriched fields if no match
                        # Contact Info
                        original_row['email'] = ''
                        original_row['email_status'] = 'no_match'
                        original_row['email_fraud_score'] = ''
                        original_row['email_deliverability'] = ''
                        original_row['email_leaked'] = ''
                        original_row['phone_number'] = ''

                        # Professional
                        original_row['title'] = ''
                        original_row['linkedin_url'] = ''

                        # Location
                        original_row['city'] = ''
                        original_row['state'] = ''
                        original_row['country'] = ''

                        # Additional fields
                        original_row['seniority'] = ''
                        original_row['departments'] = ''

                    results.append(original_row)
            
            # Update progress
            progress = min((i + batch_size) / total_rows, 1.0)
            progress_callback(progress, f"Processed {min(i + batch_size, total_rows)}/{total_rows} rows")
        
        return pd.DataFrame(results)

def main():
    st.set_page_config(page_title="Apollo Bulk Enrichment", layout="wide")
    
    st.title("🚀 Apollo Lead Enrichment Tool")
    st.markdown("Enrich leads in bulk using Apollo.io API")
    
    # Sidebar configuration
    with st.sidebar:
        st.header("Configuration")

        api_key = st.text_input("Apollo API Key", type="password", help="Get your API key from Apollo.io Settings")

        st.divider()

        st.subheader("Email Validation (Optional)")
        ipqs_api_key = st.text_input("IPQS API Key", type="password", help="Optional: Get your API key from IPQualityScore.com for email validation")

        if ipqs_api_key:
            st.success("✅ Email validation enabled")
        else:
            st.info("💡 Add IPQS API key to validate emails")

        st.divider()

        st.subheader("Rate Limits")
        st.markdown("Set according to your Apollo plan")
        
        plan_type = st.selectbox("Select Plan", ["Free (50/min)", "Basic/Pro (200/min)", "Custom"])
        
        if plan_type == "Free (50/min)":
            per_minute = 50
            per_hour = 600
            per_day = 600
        elif plan_type == "Basic/Pro (200/min)":
            per_minute = 100  # 50% for bulk endpoint
            per_hour = 400
            per_day = 2000
        else:
            per_minute = st.number_input("Per Minute", value=100, min_value=1)
            per_hour = st.number_input("Per Hour", value=400, min_value=1)
            per_day = st.number_input("Per Day", value=2000, min_value=1)
        
        rate_limits = {
            'per_minute': per_minute,
            'per_hour': per_hour,
            'per_day': per_day
        }

        st.divider()
        debug_mode = st.checkbox("Show Debug Messages", value=False, help="Toggle to show/hide API request and response details")

    # Main area
    st.header("Upload CSV")
    st.markdown("Upload any CSV file and map the columns below")

    uploaded_file = st.file_uploader("Choose CSV file", type=['csv'])

    if uploaded_file:
        # Read CSV
        df = pd.read_csv(uploaded_file)

        # Clean the dataframe
        # 1. Remove columns with "Unnamed" in the name (pandas auto-generates these for empty columns)
        df = df.loc[:, ~df.columns.str.contains('^Unnamed')]

        # 2. Remove completely empty columns
        df = df.dropna(axis=1, how='all')

        # 3. Strip whitespace from column names
        df.columns = df.columns.str.strip()

        # 4. Remove columns that are all empty strings
        for col in df.columns:
            if df[col].astype(str).str.strip().eq('').all():
                df = df.drop(columns=[col])

        st.success(f"✅ Loaded CSV with {len(df.columns)} columns and {len(df)} rows")

        st.subheader("Preview")
        st.dataframe(df.head(10), use_container_width=True)

        # Column mapping section
        st.subheader("Map Your Columns")
        st.markdown("Select which columns from your CSV correspond to the required fields")

        # Get available columns and add a "None" option
        available_columns = ['(None)'] + list(df.columns)

        col1, col2 = st.columns(2)

        with col1:
            first_name_col = st.selectbox(
                "First Name Column *",
                options=available_columns,
                help="Select the column containing first names"
            )
            last_name_col = st.selectbox(
                "Last Name Column *",
                options=available_columns,
                help="Select the column containing last names"
            )

        with col2:
            company_domain_col = st.selectbox(
                "Company Domain Column",
                options=available_columns,
                help="Select the column containing company domains (e.g., apple.com)"
            )
            company_name_col = st.selectbox(
                "Company Name Column",
                options=available_columns,
                help="Select the column containing company names (optional, for future enrichment)"
            )

        # Create column mapping
        column_mapping = {}
        if first_name_col != '(None)':
            column_mapping['first_name'] = first_name_col
        if last_name_col != '(None)':
            column_mapping['last_name'] = last_name_col
        if company_domain_col != '(None)':
            column_mapping['company_domain'] = company_domain_col
        if company_name_col != '(None)':
            column_mapping['company_name'] = company_name_col

        # Validate required mappings
        required_fields = ['first_name', 'last_name']
        missing_fields = [field for field in required_fields if field not in column_mapping]

        if missing_fields:
            st.warning(f"⚠️ Please map required fields: {', '.join(missing_fields)}")
        else:
            if 'company_domain' not in column_mapping:
                st.info("💡 Note: Company domain is recommended for better match rates")

            st.success(f"✅ Found {len(df)} rows to enrich")

            estimated_time = (len(df) / 10) / (rate_limits['per_minute'] / 60)
            st.info(f"⏱️ Estimated time: ~{int(estimated_time)} minutes")

            if st.button("Start Enrichment", type="primary", disabled=not api_key):
                if not api_key:
                    st.error("Please enter your Apollo API key in the sidebar")
                else:
                    enricher = ApolloEnricher(api_key, rate_limits, debug_mode, ipqs_api_key)

                    progress_bar = st.progress(0)
                    status_text = st.empty()

                    def update_progress(progress, message):
                        progress_bar.progress(progress)
                        status_text.text(message)

                    start_time = time.time()

                    # Step 1: Enrich missing domains using Clearbit (if company_name is mapped)
                    with st.spinner("Step 1: Enriching domains with Clearbit..."):
                        df_with_domains = enricher.enrich_domains(df, column_mapping, update_progress)

                    # Step 2: Enrich leads with Apollo (includes email validation if IPQS enabled)
                    validation_msg = " + validating emails with IPQS" if ipqs_api_key else ""
                    with st.spinner(f"Step 2: Enriching leads with Apollo{validation_msg}..."):
                        enriched_df = enricher.process_csv(df_with_domains, update_progress, column_mapping)

                    elapsed_time = time.time() - start_time

                    # Show validation summary if IPQS was used
                    if ipqs_api_key:
                        validated_emails = enriched_df[enriched_df['email_status'] != 'not_validated']
                        if len(validated_emails) > 0:
                            valid_count = len(validated_emails[validated_emails['email_status'] == 'valid'])
                            total_validated = len(validated_emails[validated_emails['email_status'].isin(['valid', 'invalid', 'valid_disposable', 'valid_catch_all'])])
                            st.info(f"📧 Email Validation: {valid_count}/{total_validated} emails are valid")

                    st.success(f"✅ All enrichment complete! ({int(elapsed_time)}s)")

                    # Show results
                    st.subheader("Enriched Data")
                    st.dataframe(enriched_df, use_container_width=True)

                    # Download button
                    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                    csv = enriched_df.to_csv(index=False)
                    st.download_button(
                        label="📥 Download Enriched CSV",
                        data=csv,
                        file_name=f"enriched_leads_{timestamp}.csv",
                        mime="text/csv"
                    )

if __name__ == "__main__":
    main()
