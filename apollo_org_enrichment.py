import streamlit as st
import pandas as pd
import requests
import time
from typing import Dict, List, Optional
import json
from datetime import datetime
import os

class OrganizationEnricher:
    def __init__(self, api_key: str, rate_limits: Dict[str, int], debug_mode: bool = False):
        self.api_key = api_key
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

    def enrich_organization(self, domain: str, retry_count: int = 0) -> Optional[Dict]:
        """Enrich a single organization by domain"""
        # Check rate limits before making request
        can_proceed, wait_time = self._check_rate_limits()
        if not can_proceed:
            if self.debug_mode:
                st.write(f"DEBUG - Apollo rate limit reached, waiting {wait_time:.1f} seconds...")
            st.info(f"⏳ Rate limit reached, waiting {int(wait_time)} seconds...")
            time.sleep(wait_time + 1)

        url = f"{self.base_url}/organizations/enrich"

        headers = {
            "Content-Type": "application/json",
            "Cache-Control": "no-cache",
            "X-Api-Key": self.api_key
        }

        payload = {
            "domain": domain
        }

        # Debug: Print what we're sending
        if self.debug_mode:
            st.write("DEBUG - Sending payload:", payload)

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)

            # Check for rate limit BEFORE recording the call
            if response.status_code == 429:
                if retry_count >= 3:
                    st.error(f"Rate limit exceeded after 3 retries for domain: {domain}")
                    return None

                # Don't record this call since we're rate limited
                if self.debug_mode:
                    st.write(f"DEBUG - Got 429 rate limit, waiting 60 seconds (retry {retry_count + 1}/3)...")
                st.warning(f"⏳ Rate limited by Apollo, waiting 60 seconds... (retry {retry_count + 1}/3)")
                time.sleep(60)
                return self.enrich_organization(domain, retry_count + 1)

            # Only record successful calls (not rate limited)
            self._record_call()

            response.raise_for_status()
            data = response.json()

            # Debug: Print the API response structure
            if self.debug_mode:
                st.write("DEBUG - API Response:", data)

            return data.get('organization', None)

        except requests.exceptions.RequestException as e:
            st.error(f"API Error for {domain}: {str(e)}")
            if self.debug_mode:
                st.write(f"DEBUG - Response status: {response.status_code if 'response' in locals() else 'N/A'}")
                st.write(f"DEBUG - Response text: {response.text if 'response' in locals() else 'N/A'}")
            return None

    def process_csv(self, df: pd.DataFrame, progress_callback, column_mapping: Dict[str, str]) -> pd.DataFrame:
        """Process entire CSV"""
        results = []
        total_rows = len(df)

        company_domain_col = column_mapping.get('company_domain')
        company_name_col = column_mapping.get('company_name')

        for idx, row in df.iterrows():
            # Create a clean original_row dict with ONLY the data we want to preserve
            original_row = {}

            # Get domain
            domain = None
            if company_domain_col and pd.notna(row.get(company_domain_col)):
                domain = str(row[company_domain_col]).strip()

            # Add mapped original fields (standardized names)
            if company_domain_col:
                original_row['domain'] = df.iloc[idx].get(company_domain_col, '')
            if company_name_col:
                original_row['company_name'] = df.iloc[idx].get(company_name_col, '')

            # Add domain source tracking
            original_row['domain_source'] = df.iloc[idx].get('domain_source', '')

            # Enrich organization if we have a domain
            if domain:
                org_data = self.enrich_organization(domain)

                if org_data:
                    # Standardized Company Context fields
                    original_row['company_name'] = org_data.get('name', '') or original_row.get('company_name', '')
                    original_row['domain'] = org_data.get('website_url', '') or domain

                    # Location (headquarters)
                    original_row['city'] = org_data.get('city', '')
                    original_row['state'] = org_data.get('state', '')
                    original_row['country'] = org_data.get('country', '')

                    # Contact Info (company-level)
                    original_row['phone_number'] = org_data.get('phone', '')

                    # Organization-specific fields (firmographic data)
                    original_row['org_industry'] = org_data.get('industry', '')
                    original_row['org_keywords'] = ', '.join(org_data.get('keywords', []))
                    original_row['org_description'] = org_data.get('short_description', '')
                    original_row['org_founded_year'] = org_data.get('founded_year', '')
                    original_row['org_employee_count'] = org_data.get('estimated_num_employees', '')
                    original_row['org_linkedin_url'] = org_data.get('linkedin_url', '')
                    original_row['org_facebook_url'] = org_data.get('facebook_url', '')
                    original_row['org_twitter_url'] = org_data.get('twitter_url', '')

                    # Get primary phone
                    if org_data.get('primary_phone'):
                        original_row['org_primary_phone'] = org_data['primary_phone'].get('number', '')
                    else:
                        original_row['org_primary_phone'] = ''

                    # Technology stack
                    if org_data.get('current_technologies'):
                        tech_names = [tech.get('name', '') for tech in org_data['current_technologies']]
                        original_row['org_technologies'] = ', '.join(tech_names)
                    else:
                        original_row['org_technologies'] = ''

                else:
                    # Add empty enriched fields if no match
                    # Location
                    original_row['city'] = ''
                    original_row['state'] = ''
                    original_row['country'] = ''

                    # Contact Info
                    original_row['phone_number'] = ''

                    # Organization-specific fields
                    original_row['org_industry'] = ''
                    original_row['org_keywords'] = ''
                    original_row['org_description'] = ''
                    original_row['org_founded_year'] = ''
                    original_row['org_employee_count'] = ''
                    original_row['org_linkedin_url'] = ''
                    original_row['org_facebook_url'] = ''
                    original_row['org_twitter_url'] = ''
                    original_row['org_primary_phone'] = ''
                    original_row['org_technologies'] = ''
            else:
                # No domain - add empty fields
                # Location
                original_row['city'] = ''
                original_row['state'] = ''
                original_row['country'] = ''

                # Contact Info
                original_row['phone_number'] = ''

                # Organization-specific fields
                original_row['org_industry'] = ''
                original_row['org_keywords'] = ''
                original_row['org_description'] = ''
                original_row['org_founded_year'] = ''
                original_row['org_employee_count'] = ''
                original_row['org_linkedin_url'] = ''
                original_row['org_facebook_url'] = ''
                original_row['org_twitter_url'] = ''
                original_row['org_primary_phone'] = ''
                original_row['org_technologies'] = ''

            results.append(original_row)

            # Update progress
            progress = (idx + 1) / total_rows
            progress_callback(progress, f"Processed {idx + 1}/{total_rows} organizations")

        return pd.DataFrame(results)

def main():
    st.set_page_config(page_title="Apollo Organization Enrichment", layout="wide")

    st.title("🏢 Apollo Organization Enrichment Tool")
    st.markdown("Enrich company/organization data in bulk using Apollo.io API")

    # Sidebar configuration
    with st.sidebar:
        st.header("Configuration")

        api_key = st.text_input("Apollo API Key", type="password", help="Get your API key from Apollo.io Settings")

        st.subheader("Rate Limits")
        st.markdown("Set according to your Apollo plan")

        plan_type = st.selectbox("Select Plan", ["Free (50/min)", "Basic/Pro (200/min)", "Custom"])

        if plan_type == "Free (50/min)":
            per_minute = 50
            per_hour = 600
            per_day = 600
        elif plan_type == "Basic/Pro (200/min)":
            per_minute = 200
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
    st.markdown("Upload any CSV file with company data and map the columns below")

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
        st.markdown("Select which columns from your CSV correspond to company information")

        # Get available columns and add a "None" option
        available_columns = ['(None)'] + list(df.columns)

        col1, col2 = st.columns(2)

        with col1:
            company_domain_col = st.selectbox(
                "Company Domain Column",
                options=available_columns,
                help="Select the column containing company domains (e.g., apple.com)"
            )

        with col2:
            company_name_col = st.selectbox(
                "Company Name Column",
                options=available_columns,
                help="Select the column containing company names (used to find domains via Clearbit if missing)"
            )

        # Create column mapping
        column_mapping = {}
        if company_domain_col != '(None)':
            column_mapping['company_domain'] = company_domain_col
        if company_name_col != '(None)':
            column_mapping['company_name'] = company_name_col

        # Validate mappings
        if not column_mapping.get('company_domain') and not column_mapping.get('company_name'):
            st.warning("⚠️ Please map at least Company Domain or Company Name")
        else:
            if not column_mapping.get('company_domain') and column_mapping.get('company_name'):
                st.info("💡 Will use Clearbit to find domains from company names")

            st.success(f"✅ Found {len(df)} organizations to enrich")

            estimated_time = len(df) / (rate_limits['per_minute'] / 60)
            st.info(f"⏱️ Estimated time: ~{int(estimated_time)} minutes")

            if st.button("Start Enrichment", type="primary", disabled=not api_key):
                if not api_key:
                    st.error("Please enter your Apollo API key in the sidebar")
                else:
                    enricher = OrganizationEnricher(api_key, rate_limits, debug_mode)

                    progress_bar = st.progress(0)
                    status_text = st.empty()

                    def update_progress(progress, message):
                        progress_bar.progress(progress)
                        status_text.text(message)

                    start_time = time.time()

                    # Step 1: Enrich missing domains using Clearbit (if company_name is mapped)
                    if column_mapping.get('company_name'):
                        with st.spinner("Step 1: Enriching domains with Clearbit..."):
                            df_with_domains = enricher.enrich_domains(df, column_mapping, update_progress)
                    else:
                        df_with_domains = df

                    # Step 2: Enrich organizations with Apollo
                    with st.spinner("Step 2: Enriching organizations with Apollo..."):
                        enriched_df = enricher.process_csv(df_with_domains, update_progress, column_mapping)

                    elapsed_time = time.time() - start_time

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
                        file_name=f"enriched_organizations_{timestamp}.csv",
                        mime="text/csv"
                    )

if __name__ == "__main__":
    main()
