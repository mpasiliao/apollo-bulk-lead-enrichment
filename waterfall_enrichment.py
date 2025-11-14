import streamlit as st
import pandas as pd
import requests
import time
from typing import Dict, List, Optional
import json
from datetime import datetime
import os

class WaterfallEnricher:
    def __init__(self, api_key: str, rate_limits: Dict[str, int], debug_mode: bool = False, ipqs_api_key: Optional[str] = None, adapt_api_key: Optional[str] = None, uplead_api_key: Optional[str] = None, use_apollo: bool = True, use_adapt: bool = True, use_uplead: bool = True, use_ipqs: bool = True):
        self.api_key = api_key
        self.ipqs_api_key = ipqs_api_key
        self.adapt_api_key = adapt_api_key
        self.uplead_api_key = uplead_api_key
        self.rate_limits = rate_limits
        self.base_url = "https://api.apollo.io/api/v1"
        self.adapt_base_url = "https://api.adapt.io/v3"
        self.uplead_base_url = "https://api.uplead.com/v2"
        self.adapt_email = None  # Will be set if provided
        self.debug_mode = debug_mode

        # Toggle settings
        self.use_apollo = use_apollo
        self.use_adapt = use_adapt
        self.use_uplead = use_uplead
        self.use_ipqs = use_ipqs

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

        # Rate limiting tracking - Adapt.io (default conservative)
        self.adapt_minute_calls = []
        self.adapt_rate_limit = 60  # Conservative default: 60/min

        # Rate limiting tracking - UpLead (500/min per docs)
        self.uplead_minute_calls = []
        self.uplead_rate_limit = 450  # Conservative: 450/min (below 500 limit)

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

    def _check_adapt_rate_limit(self):
        """Check if we can make an Adapt.io request without exceeding rate limits"""
        now = time.time()

        # Clean old timestamps (older than 1 minute)
        self.adapt_minute_calls = [t for t in self.adapt_minute_calls if now - t < 60]

        # Check if we're at the limit
        if len(self.adapt_minute_calls) >= self.adapt_rate_limit:
            wait_time = 60 - (now - self.adapt_minute_calls[0])
            return False, wait_time

        return True, 0

    def _record_adapt_call(self):
        """Record that an Adapt.io call was made"""
        now = time.time()
        self.adapt_minute_calls.append(now)

    def enrich_with_adapt(self, first_name: str, last_name: str, domain: str) -> Optional[Dict]:
        """Enrich a single lead using Adapt.io API (two-step: search then fetch)."""
        if not self.adapt_api_key or not self.adapt_email or not first_name or not last_name or not domain:
            if self.debug_mode and not self.adapt_email:
                st.write("DEBUG - Adapt.io email not configured, skipping")
            return None

        # Check rate limit before making request
        can_proceed, wait_time = self._check_adapt_rate_limit()
        if not can_proceed:
            if self.debug_mode:
                st.write(f"DEBUG - Adapt.io rate limit reached, waiting {wait_time:.1f} seconds...")
            time.sleep(wait_time + 1)

        # Step 1: Search for contact to get contact ID
        search_url = f"{self.adapt_base_url}/contact/search"

        headers = {
            "Content-Type": "application/json",
            "email": self.adapt_email,
            "apiKey": self.adapt_api_key
        }

        search_payload = {
            "firstName": [str(first_name).strip()],
            "lastName": [str(last_name).strip()],
            "companyDomain": [str(domain).strip()],
            "required": ["EMAIL"],  # Only return contacts with emails
            "limit": 1
        }

        # Debug: Print what we're sending
        if self.debug_mode:
            st.write("DEBUG - Adapt.io search URL:", search_url)
            st.write("DEBUG - Adapt.io search payload:", search_payload)

        try:
            # Step 1: Search for contact
            response = requests.post(search_url, headers=headers, json=search_payload, timeout=30)
            self._record_adapt_call()

            if self.debug_mode:
                st.write(f"DEBUG - Adapt.io search response status: {response.status_code}")

            response.raise_for_status()
            search_data = response.json()

            if self.debug_mode:
                st.write("DEBUG - Adapt.io search response:", search_data)

            # Check if we got results
            if not search_data.get('data') or len(search_data['data']) == 0:
                if self.debug_mode:
                    st.write(f"DEBUG - No contacts found in Adapt.io for {first_name} {last_name} @ {domain}")
                return None

            contact_id = search_data['data'][0].get('id')
            if not contact_id:
                if self.debug_mode:
                    st.write(f"DEBUG - No contact ID in search result")
                return None

            # Step 2: Fetch/purchase contact details with email
            fetch_url = f"{self.adapt_base_url}/contact/fetch"
            fetch_payload = {
                "contactIds": [contact_id]
            }

            if self.debug_mode:
                st.write(f"DEBUG - Fetching contact details for ID: {contact_id}")

            # Check rate limit again
            can_proceed, wait_time = self._check_adapt_rate_limit()
            if not can_proceed:
                time.sleep(wait_time + 1)

            fetch_response = requests.post(fetch_url, headers=headers, json=fetch_payload, timeout=30)
            self._record_adapt_call()

            fetch_response.raise_for_status()
            fetch_data = fetch_response.json()

            if self.debug_mode:
                st.write("DEBUG - Adapt.io fetch response:", fetch_data)

            # Extract full contact details
            if fetch_data.get('data') and len(fetch_data['data']) > 0:
                contact = fetch_data['data'][0]
                return {
                    'email': contact.get('email', ''),
                    'phone_number': contact.get('phone', ''),
                    'title': contact.get('title', ''),
                    'linkedin_url': contact.get('linkedin', ''),
                    'city': contact.get('city', ''),
                    'state': contact.get('state', ''),
                    'country': contact.get('country', ''),
                    'source': 'adapt'
                }

            return None

        except Exception as e:
            if self.debug_mode:
                st.write(f"DEBUG - Adapt.io error for {first_name} {last_name} @ {domain}: {str(e)}")
                if hasattr(e, 'response') and hasattr(e.response, 'text'):
                    st.write(f"DEBUG - Response body: {e.response.text}")
            return None

    def _check_uplead_rate_limit(self):
        """Check if we can make an UpLead request without exceeding rate limits"""
        now = time.time()

        # Clean old timestamps (older than 1 minute)
        self.uplead_minute_calls = [t for t in self.uplead_minute_calls if now - t < 60]

        # Check if we're at the limit
        if len(self.uplead_minute_calls) >= self.uplead_rate_limit:
            wait_time = 60 - (now - self.uplead_minute_calls[0])
            return False, wait_time

        return True, 0

    def _record_uplead_call(self):
        """Record that an UpLead call was made"""
        now = time.time()
        self.uplead_minute_calls.append(now)

    def enrich_with_uplead(self, first_name: str, last_name: str, domain: str) -> Optional[Dict]:
        """Enrich a single lead using UpLead API."""
        if not self.uplead_api_key or not first_name or not last_name or not domain:
            return None

        # Check rate limit before making request
        can_proceed, wait_time = self._check_uplead_rate_limit()
        if not can_proceed:
            if self.debug_mode:
                st.write(f"DEBUG - UpLead rate limit reached, waiting {wait_time:.1f} seconds...")
            time.sleep(wait_time + 1)

        # UpLead person-search endpoint
        url = f"{self.uplead_base_url}/person-search"

        headers = {
            "Authorization": self.uplead_api_key
        }

        # UpLead accepts either GET with params or POST with JSON body
        # Using POST for consistency
        payload = {
            "first_name": str(first_name).strip(),
            "last_name": str(last_name).strip(),
            "domain": str(domain).strip()
        }

        # Debug: Print what we're sending
        if self.debug_mode:
            st.write("DEBUG - UpLead request URL:", url)
            st.write("DEBUG - UpLead payload:", payload)

        try:
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            self._record_uplead_call()

            if self.debug_mode:
                st.write(f"DEBUG - UpLead response status: {response.status_code}")

            response.raise_for_status()
            data = response.json()

            if self.debug_mode:
                st.write("DEBUG - UpLead response data:", data)

            # Extract contact data from response
            # UpLead returns data in 'data' object
            if data.get('data'):
                contact = data['data']

                # Extract emails (UpLead can return multiple)
                email = ''
                if contact.get('email_addresses') and len(contact['email_addresses']) > 0:
                    # Get first email with 'Valid' or 'Accept All' status
                    for email_obj in contact['email_addresses']:
                        if email_obj.get('email_status') in ['Valid', 'Accept All']:
                            email = email_obj.get('email', '')
                            break
                    # If no valid email found, try first email
                    if not email and contact['email_addresses']:
                        email = contact['email_addresses'][0].get('email', '')

                # Extract phone numbers (UpLead can return multiple)
                phone = ''
                if contact.get('phone_numbers') and len(contact['phone_numbers']) > 0:
                    phone = contact['phone_numbers'][0].get('number', '')

                return {
                    'email': email,
                    'phone_number': phone,
                    'title': contact.get('title', ''),
                    'linkedin_url': contact.get('linkedin_url', ''),
                    'city': contact.get('city', ''),
                    'state': contact.get('state', ''),
                    'country': contact.get('country', ''),
                    'source': 'uplead'
                }

            if self.debug_mode:
                st.write(f"DEBUG - No data found in UpLead response")

            return None

        except Exception as e:
            if self.debug_mode:
                st.write(f"DEBUG - UpLead error for {first_name} {last_name} @ {domain}: {str(e)}")
                if hasattr(e, 'response') and hasattr(e.response, 'text'):
                    st.write(f"DEBUG - Response body: {e.response.text}")
            return None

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

            # Enrich batch with Apollo (if enabled)
            if self.use_apollo:
                enriched = self.enrich_batch(people)
            else:
                # Apollo disabled - create empty results
                enriched = [None] * len(people)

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

                        # Validate email with IPQS if API key is provided AND toggle is enabled
                        if self.ipqs_api_key and self.use_ipqs and email:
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
                        original_row['enrichment_source'] = 'apollo'
                    else:
                        # Apollo didn't find a match - try Adapt.io waterfall (if enabled)
                        adapt_data = None
                        if self.adapt_api_key and self.use_adapt:
                            first_name = original_row.get('first_name', '')
                            last_name = original_row.get('last_name', '')
                            domain = original_row.get('domain', '')

                            if first_name and last_name and domain:
                                adapt_data = self.enrich_with_adapt(first_name, last_name, domain)

                        if adapt_data:
                            # Adapt.io found the lead - use its data
                            email = adapt_data.get('email', '')
                            original_row['email'] = email

                            # Validate email with IPQS if API key is provided AND toggle is enabled
                            if self.ipqs_api_key and self.use_ipqs and email:
                                validation_result = self.validate_email_ipqs(email)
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

                            original_row['phone_number'] = adapt_data.get('phone_number', '')
                            original_row['title'] = adapt_data.get('title', '')
                            original_row['linkedin_url'] = adapt_data.get('linkedin_url', '')
                            original_row['city'] = adapt_data.get('city', '')
                            original_row['state'] = adapt_data.get('state', '')
                            original_row['country'] = adapt_data.get('country', '')
                            original_row['seniority'] = ''
                            original_row['departments'] = ''
                            original_row['enrichment_source'] = 'adapt'
                        else:
                            # Adapt.io also failed - try UpLead waterfall (if enabled)
                            uplead_data = None
                            if self.uplead_api_key and self.use_uplead:
                                first_name = original_row.get('first_name', '')
                                last_name = original_row.get('last_name', '')
                                domain = original_row.get('domain', '')

                                if first_name and last_name and domain:
                                    uplead_data = self.enrich_with_uplead(first_name, last_name, domain)

                            if uplead_data:
                                # UpLead found the lead - use its data
                                email = uplead_data.get('email', '')
                                original_row['email'] = email

                                # Validate email with IPQS if API key is provided AND toggle is enabled
                                if self.ipqs_api_key and self.use_ipqs and email:
                                    validation_result = self.validate_email_ipqs(email)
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

                                original_row['phone_number'] = uplead_data.get('phone_number', '')
                                original_row['title'] = uplead_data.get('title', '')
                                original_row['linkedin_url'] = uplead_data.get('linkedin_url', '')
                                original_row['city'] = uplead_data.get('city', '')
                                original_row['state'] = uplead_data.get('state', '')
                                original_row['country'] = uplead_data.get('country', '')
                                original_row['seniority'] = ''
                                original_row['departments'] = ''
                                original_row['enrichment_source'] = 'uplead'
                            else:
                                # No enrichment provider found the lead
                                original_row['email'] = ''
                                original_row['email_status'] = 'no_match'
                                original_row['email_fraud_score'] = ''
                                original_row['email_deliverability'] = ''
                                original_row['email_leaked'] = ''
                                original_row['phone_number'] = ''
                                original_row['title'] = ''
                                original_row['linkedin_url'] = ''
                                original_row['city'] = ''
                                original_row['state'] = ''
                                original_row['country'] = ''
                                original_row['seniority'] = ''
                                original_row['departments'] = ''
                                original_row['enrichment_source'] = 'none'

                    results.append(original_row)
            
            # Update progress
            progress = min((i + batch_size) / total_rows, 1.0)
            progress_callback(progress, f"Processed {min(i + batch_size, total_rows)}/{total_rows} rows")
        
        return pd.DataFrame(results)

def main():
    st.set_page_config(page_title="Waterfall Enrichment", layout="wide")
    
    st.title("🌊 Waterfall Lead Enrichment Tool")
    st.markdown("Enrich leads using waterfall enrichment: Clearbit → Apollo → Adapt.io → UpLead → IPQS")
    
    # Sidebar configuration
    with st.sidebar:
        st.header("Configuration")

        st.subheader("API Keys")

        api_key = st.text_input("Apollo API Key", type="password", help="Get your API key from Apollo.io Settings")

        ipqs_api_key = st.text_input("IPQS API Key", type="password", help="Optional: Get your API key from IPQualityScore.com for email validation")

        adapt_api_key = st.text_input("Adapt.io API Key", type="password", help="Optional: Get your API key from Adapt.io for waterfall enrichment")

        adapt_email = st.text_input("Adapt.io Account Email", type="default", help="Optional: Your Adapt.io account email (required for API authentication)")

        uplead_api_key = st.text_input("UpLead API Key", type="password", help="Optional: Get your API key from UpLead for waterfall enrichment")

        st.divider()

        st.subheader("Enable/Disable APIs")
        st.markdown("Choose which enrichment sources to use")

        # Toggles for each API
        use_apollo = st.checkbox("Use Apollo.io", value=True, help="Primary contact enrichment", disabled=not api_key)
        use_adapt = st.checkbox("Use Adapt.io", value=True, help="2nd tier fallback enrichment", disabled=not adapt_api_key)
        use_uplead = st.checkbox("Use UpLead", value=True, help="3rd tier fallback enrichment", disabled=not uplead_api_key)
        use_ipqs = st.checkbox("Use IPQS Email Validation", value=True, help="Validate enriched emails", disabled=not ipqs_api_key)

        # Show active enrichment flow
        st.markdown("**Active Enrichment Flow:**")
        active_flow = []
        enrichment_sources = []

        if use_apollo and api_key:
            enrichment_sources.append("Apollo")
        if use_adapt and adapt_api_key:
            enrichment_sources.append("Adapt")
        if use_uplead and uplead_api_key:
            enrichment_sources.append("UpLead")

        if enrichment_sources:
            if len(enrichment_sources) > 1:
                active_flow.append(" → ".join(enrichment_sources) + " (waterfall)")
            else:
                active_flow.append(enrichment_sources[0])

        if use_ipqs and ipqs_api_key:
            active_flow.append("IPQS validation")

        if active_flow:
            st.info(" → ".join(active_flow))
        else:
            st.warning("⚠️ No enrichment APIs enabled")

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
                    enricher = WaterfallEnricher(api_key, rate_limits, debug_mode, ipqs_api_key, adapt_api_key, uplead_api_key, use_apollo, use_adapt, use_uplead, use_ipqs)
                    # Set Adapt.io email for authentication
                    if adapt_email:
                        enricher.adapt_email = adapt_email

                    progress_bar = st.progress(0)
                    status_text = st.empty()

                    def update_progress(progress, message):
                        progress_bar.progress(progress)
                        status_text.text(message)

                    start_time = time.time()

                    # Step 1: Enrich missing domains using Clearbit (if company_name is mapped)
                    with st.spinner("Step 1: Enriching domains with Clearbit..."):
                        df_with_domains = enricher.enrich_domains(df, column_mapping, update_progress)

                    # Step 2: Enrich leads with active APIs
                    waterfall_msg_parts = []
                    if use_apollo and api_key:
                        waterfall_msg_parts.append("Apollo")
                    if use_adapt and adapt_api_key:
                        waterfall_msg_parts.append("Adapt")
                    if use_uplead and uplead_api_key:
                        waterfall_msg_parts.append("UpLead")
                    if use_ipqs and ipqs_api_key:
                        waterfall_msg_parts.append("IPQS validation")

                    waterfall_msg = " → ".join(waterfall_msg_parts) if waterfall_msg_parts else "No APIs enabled"
                    with st.spinner(f"Step 2: Enriching leads with {waterfall_msg}..."):
                        enriched_df = enricher.process_csv(df_with_domains, update_progress, column_mapping)

                    elapsed_time = time.time() - start_time

                    # Show enrichment summary (only show counts for enabled APIs)
                    summary_parts = []
                    if use_apollo:
                        apollo_count = len(enriched_df[enriched_df['enrichment_source'] == 'apollo'])
                        summary_parts.append(f"Apollo: {apollo_count}")
                    if use_adapt:
                        adapt_count = len(enriched_df[enriched_df['enrichment_source'] == 'adapt'])
                        summary_parts.append(f"Adapt.io: {adapt_count}")
                    if use_uplead:
                        uplead_count = len(enriched_df[enriched_df['enrichment_source'] == 'uplead'])
                        summary_parts.append(f"UpLead: {uplead_count}")

                    no_match_count = len(enriched_df[enriched_df['enrichment_source'] == 'none'])
                    summary_parts.append(f"No Match: {no_match_count}")

                    st.info(f"📊 Enrichment Sources: {', '.join(summary_parts)}")

                    # Show validation summary if IPQS was used
                    if use_ipqs and ipqs_api_key:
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
