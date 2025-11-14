# Apollo Organization Enrichment Tool

Enrich company/organization data in bulk using Apollo.io API with automatic domain discovery via Clearbit.

## Setup

Same as the lead enrichment tool:

1. Install Python 3.8+

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Get your Apollo API key:
   - Go to apollo.io → Settings → Integrations → API
   - Create or copy your API key

4. Run the tool:
```bash
streamlit run apollo_org_enrichment.py
```

## Usage

1. **Prepare your CSV** with company data (any column names are fine)

2. **Configure settings** in the sidebar:
   - Enter your Apollo API key
   - Select your plan (determines rate limits)
   - Optional: Enable "Show Debug Messages" to see API request/response details

3. **Upload CSV** and map your columns:
   - **Company Domain** - Column with company domains (e.g., apple.com)
   - **Company Name** - Column with company names (used to auto-find domains via Clearbit if missing)
   - *At least one is required*

4. **Click "Start Enrichment"** to begin processing:
   - **Step 1**: Tool automatically enriches missing domains using Clearbit (if company_name is provided)
   - **Step 2**: Apollo enriches all organizations with company data

5. **Download results** when complete

## Output Fields

The enriched CSV will include:
- Your original columns (all preserved)
- **Standardized Company Context:**
  - `company_name` - Official company name (from Apollo or your mapping)
  - `domain` - Company website domain (from your mapping or enriched by Clearbit)
  - `domain_source` - Tracks where domain came from:
    - `original` - Domain was in your original CSV
    - `clearbit` - Domain was found by Clearbit using company name
    - `not_found` - Clearbit couldn't find a domain
    - (empty) - No company name provided for lookup
- **Standardized Location (Headquarters):**
  - `city` - City
  - `state` - State/Province
  - `country` - Country
- **Standardized Contact Info (Company-level):**
  - `phone_number` - Company phone number
- **Organization-Specific Fields (Firmographic Data):**
  - `org_industry` - Industry/sector
  - `org_keywords` - Related keywords (comma-separated)
  - `org_description` - Short company description
  - `org_founded_year` - Year founded
  - `org_employee_count` - Estimated number of employees
  - `org_linkedin_url` - LinkedIn company page
  - `org_facebook_url` - Facebook page
  - `org_twitter_url` - Twitter/X profile
  - `org_primary_phone` - Primary phone number (alternate)
  - `org_technologies` - Technology stack (comma-separated)

## Rate Limits

### Apollo API
**Free Plan:** 50/min, 600/day
**Basic/Pro:** 200/min, 400/hour, 2000/day

### Clearbit API (Domain Enrichment)
**Free:** 600 requests/min (no API key required)

The tool automatically handles rate limiting for both APIs and waits when limits are hit.

## CSV Example

Your CSV can have any column names. Here are some examples:

**Example 1 - With domains:**
```csv
company_name,company_domain
Apple Inc.,apple.com
Google LLC,google.com
```

**Example 2 - Without domains (uses Clearbit):**
```csv
Company Name
Apple Inc.
Google
Microsoft
```

**Example 3 - Mixed:**
```csv
org_name,website
Apple Inc.,apple.com
Google,
Microsoft,microsoft.com
```

Just map your columns in the UI after upload!

## Features

- **Flexible Column Mapping**: Upload any CSV format and map columns via UI
- **Automatic Domain Enrichment**: Missing domains automatically enriched using Clearbit (free, no API key required)
- **Two-Step Enrichment Process**:
  1. Clearbit finds missing domains from company names
  2. Apollo enriches organizations with company data
- **Domain Source Tracking**: See which domains were original, enriched by Clearbit, or not found
- **Intelligent Rate Limiting**: Respects both Apollo and Clearbit API limits
- **Auto-Retry**: Automatically retries on rate limit errors
- **Real-time Progress**: Displays progress bar and status updates
- **Debug Mode**: Toggle debug messages to troubleshoot API issues
- **In-Memory Processing**: All enrichment happens in memory (no data saved to disk except your download)

## Use Cases

- **Market Research**: Enrich lists of companies with detailed firmographic data
- **Sales Intelligence**: Get company size, industry, and technology stack for prospect targeting
- **Lead Scoring**: Use employee count, funding, and technologies for better qualification
- **CRM Enhancement**: Enrich existing CRM data with up-to-date company information
- **Competitive Analysis**: Build comprehensive profiles of competitors and partners

## Debugging

If you're experiencing issues with enrichment:

1. Enable **"Show Debug Messages"** in the sidebar
2. Run the enrichment process
3. Check the debug output for:
   - Clearbit domain lookup results
   - API request payload (what domain you're sending)
   - API response (what Apollo returns)
   - Any error messages or status codes

Common issues:
- **No domain found**: Clearbit couldn't match the company name - try providing the domain directly
- **NULL organization data**: Apollo couldn't find the organization - verify domain is correct
- **API errors**: Check your API key and rate limits
- **Missing data**: Some fields may be empty if Apollo doesn't have that information

## Differences from Lead Enrichment Tool

**Lead Enrichment (`apollo_enrichment.py`):**
- Enriches **people/contacts** (email, phone, LinkedIn, job title)
- Requires: first_name, last_name, company_domain
- Uses Apollo's `people/bulk_match` endpoint
- Returns individual contact information

**Organization Enrichment (`apollo_org_enrichment.py`):**
- Enriches **companies/organizations** (industry, employee count, technologies)
- Requires: company_domain OR company_name
- Uses Apollo's `organizations/enrich` endpoint
- Returns company-level information

Use lead enrichment when you need contact information, and organization enrichment when you need company data.
