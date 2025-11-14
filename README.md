# Apollo Bulk Enrichment Tools

Two powerful tools for enriching data in bulk using Apollo.io API:

1. **Lead Enrichment** (`apollo_enrichment.py`) - Enrich contact/people data
2. **Organization Enrichment** (`apollo_org_enrichment.py`) - Enrich company/organization data

Both tools feature automatic domain discovery using Clearbit API (no API key required). The lead enrichment tool also supports optional email validation via IPQS API.

## Which Tool to Use?

### Lead Enrichment Tool
**Use for:** Finding contact information for specific people
- **Input:** First name, last name, company domain (and optionally company name)
- **Output:** Email (with optional validation), phone, LinkedIn, job title, seniority, departments, location
- **Validation:** Optional IPQS email validation for deliverability, fraud detection, and breach checking
- **Run:** `streamlit run apollo_enrichment.py`
- **Docs:** See main README sections below

### Organization Enrichment Tool
**Use for:** Getting company/organization data
- **Input:** Company domain and/or company name
- **Output:** Industry, employee count, founded year, technologies, social profiles, description
- **Run:** `streamlit run apollo_org_enrichment.py`
- **Docs:** See [README_ORG_ENRICHMENT.md](README_ORG_ENRICHMENT.md)

---

# Lead Enrichment Tool

## Setup

1. Install Python 3.8+

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Get your Apollo API key:
   - Go to apollo.io → Settings → Integrations → API
   - Create or copy your API key

4. (Optional) Get your IPQS API key for email validation:
   - Go to ipqualityscore.com → Sign up for free account
   - Get your API key from the dashboard
   - Note: Free tier includes 5,000 email validations/month

5. Run the tool:
```bash
streamlit run apollo_enrichment.py
```

## Usage

1. **Prepare your CSV** with lead data (any column names are fine)

2. **Configure settings** in the sidebar:
   - Enter your Apollo API key (required)
   - Optional: Enter your IPQS API key to enable email validation
   - Select your plan (determines rate limits)
   - Optional: Enable "Show Debug Messages" to see API request/response details

3. **Upload CSV** and map your columns:
   - **First Name** (required) - Column containing first names
   - **Last Name** (required) - Column containing last names
   - **Company Domain** (recommended) - Column with company domains (e.g., apple.com)
   - **Company Name** (optional) - Column with company names (used to auto-find domains via Clearbit)

4. **Click "Start Enrichment"** to begin processing:
   - **Step 1**: Tool automatically enriches missing domains using Clearbit (if company_name is provided)
   - **Step 2**: Apollo enriches all leads with email, title, LinkedIn, etc.
   - **Step 2 (cont)**: If IPQS API key provided, validates all enriched emails

5. **Download results** when complete

## Output Fields

The enriched CSV will include:
- Your original columns (all preserved)
- **Standardized Contact Info:**
  - `first_name` - Mapped from your selected column
  - `last_name` - Mapped from your selected column
  - `email` - Work email address
  - `email_status` - Email validation status:
    - `valid` - Email is valid and deliverable
    - `valid_disposable` - Valid but disposable email (e.g., temp-mail services)
    - `valid_catch_all` - Valid but catch-all domain (accepts all emails)
    - `invalid` - Email is invalid/undeliverable
    - `not_validated` - IPQS API key not provided
    - `no_match` - Apollo couldn't find the person
    - `validation_failed` - IPQS validation encountered an error
  - `email_fraud_score` - IPQS fraud score (0-100, higher = riskier)
  - `email_deliverability` - Deliverability status (high, medium, low)
  - `email_leaked` - Whether email was found in data breaches (true/false)
  - `phone_number` - Phone number
- **Standardized Location:**
  - `city` - City
  - `state` - State/Province
  - `country` - Country
- **Standardized Professional:**
  - `title` - Job title
  - `linkedin_url` - LinkedIn profile URL
- **Standardized Company Context:**
  - `company_name` - Mapped from your selected column (if provided)
  - `domain` - Company domain (mapped from your column or enriched by Clearbit)
  - `domain_source` - Tracks where domain came from:
    - `original` - Domain was in your original CSV
    - `clearbit` - Domain was found by Clearbit using company name
    - `not_found` - Clearbit couldn't find a domain
    - (empty) - No company name provided for lookup
- **Additional Fields:**
  - `seniority` - Seniority level
  - `departments` - Departments (comma-separated)

## Rate Limits

### Apollo API
**Free Plan:** 50/min, 600/day
**Basic/Pro:** 200/min, 400/hour, 2000/day

### Clearbit API (Domain Enrichment)
**Free:** 600 requests/min (no API key required)

### IPQS API (Email Validation)
**Free Tier:** 5,000 validations/month, ~60/min
**Paid Plans:** Higher limits based on subscription

The tool automatically handles rate limiting for all APIs and waits when limits are hit.

## CSV Example

Your CSV can have any column names. The tool automatically cleans:
- Empty/unnamed columns (e.g., from trailing commas)
- Columns with only whitespace
- Columns named "Unnamed: X"

Here are some examples:

**Example 1 - Simple format:**
```csv
first_name,last_name,company_domain
John,Smith,apple.com
Jane,Doe,google.com
```

**Example 2 - Custom column names:**
```csv
First Name,Last Name,Company,Website
John,Smith,Apple Inc.,apple.com
Jane,Doe,Google,google.com
```

**Example 3 - With company name for future enrichment:**
```csv
fname,lname,org_name,org_domain
John,Smith,Apple Inc.,apple.com
Jane,Doe,Google,
```

Just map your columns in the UI after upload!

## Features

- **Flexible Column Mapping**: Upload any CSV format and map columns via UI
- **Automatic Domain Enrichment**: Missing domains automatically enriched using Clearbit (free, no API key required)
- **Waterfall Enrichment Process**:
  1. Clearbit finds missing domains from company names
  2. Apollo enriches leads with contact info
  3. IPQS validates enriched emails (optional)
- **Email Validation with IPQS**: Verify email deliverability, detect disposable emails, check fraud scores, and identify leaked credentials
- **Domain Source Tracking**: See which domains were original, enriched by Clearbit, or not found
- **Batch Processing**: Processes 10 leads per API call for efficiency
- **Intelligent Rate Limiting**: Automatically handles rate limits for Apollo, Clearbit, and IPQS
- **Auto-Retry**: Automatically retries on rate limit errors
- **Real-time Progress**: Displays progress bar and status updates
- **Debug Mode**: Toggle debug messages to troubleshoot API issues
- **In-Memory Processing**: All enrichment happens in memory (no data saved to disk except your download)

## Debugging

If you're experiencing issues with enrichment:

1. Enable **"Show Debug Messages"** in the sidebar
2. Run the enrichment process
3. Check the debug output for:
   - API request payload (what data you're sending)
   - API response (what Apollo returns)
   - Any error messages or status codes

Common issues:
- **NULL matches**: Apollo couldn't find the person - verify names and domain are correct
- **API errors**: Check your API key and rate limits
- **Missing data**: Some fields may be empty if Apollo doesn't have that information
