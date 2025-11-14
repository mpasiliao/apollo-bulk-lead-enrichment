# Waterfall Lead Enrichment Tool

Advanced lead enrichment using multi-API waterfall architecture for maximum data coverage.

## Overview

The Waterfall Enrichment Tool automatically tries multiple data providers in sequence to maximize enrichment success rates:

1. **Clearbit** → Finds missing company domains from company names
2. **Apollo.io** → Primary contact enrichment (email, phone, LinkedIn, etc.)
3. **Adapt.io** → 2nd tier fallback enrichment for leads Apollo couldn't find
4. **UpLead** → 3rd tier fallback enrichment for leads Apollo and Adapt.io couldn't find
5. **IPQS** → Validates emails from all enrichment sources

## When to Use This Tool

Use the waterfall enrichment tool when:
- You need maximum data coverage
- You have API keys for multiple providers
- You want automatic fallback when primary providers fail
- You need to know which provider enriched each lead

## Setup

1. Install Python 3.8+

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Get your API keys:
   - **Apollo.io** (required): apollo.io → Settings → Integrations → API
   - **IPQS** (optional): ipqualityscore.com → Free tier: 5,000 validations/month
   - **Adapt.io** (optional):
     - Get API key from adapt.io dashboard
     - **Important**: Also need your Adapt.io account email for authentication
   - **UpLead** (optional): uplead.com → Account Settings → API key

4. Run the tool:
```bash
streamlit run waterfall_enrichment.py
```

## How Waterfall Enrichment Works

### For Each Lead:

1. **Domain Enrichment** (if needed):
   - If domain is missing but company name is provided
   - Clearbit automatically finds the domain

2. **Primary Enrichment** (Apollo):
   - Attempts to enrich the lead with Apollo.io
   - If successful → validates email with IPQS (if enabled)
   - Marks source as `apollo`

3. **2nd Tier Fallback** (Adapt.io):
   - **Only triggered if Apollo fails** (no match found)
   - Attempts to enrich the same lead with Adapt.io
   - If successful → validates email with IPQS (if enabled)
   - Marks source as `adapt`

4. **3rd Tier Fallback** (UpLead):
   - **Only triggered if both Apollo and Adapt.io fail**
   - Attempts to enrich the same lead with UpLead
   - If successful → validates email with IPQS (if enabled)
   - Marks source as `uplead`

5. **Final Result**:
   - If all providers fail → marks source as `none`
   - You get the best available data from whichever provider succeeded first

## Output Fields

All standardized fields from the base enrichment tool, plus:

- **`enrichment_source`** - Which provider enriched this lead:
  - `apollo` - Enriched by Apollo.io (1st tier)
  - `adapt` - Enriched by Adapt.io (2nd tier - Apollo failed)
  - `uplead` - Enriched by UpLead (3rd tier - Apollo & Adapt.io failed)
  - `none` - No provider found the lead

All other fields remain the same as the standard lead enrichment tool.

## Usage

1. **Prepare your CSV** with lead data

2. **Configure API keys** in the sidebar:
   - Apollo API key (required)
   - IPQS API key (optional - for email validation)
   - Adapt.io API key (optional - for 2nd tier fallback)
   - Adapt.io Account Email (required if using Adapt.io)
   - UpLead API key (optional - for 3rd tier fallback)

3. **Upload CSV** and map your columns:
   - First Name (required)
   - Last Name (required)
   - Company Domain (recommended)
   - Company Name (optional - for Clearbit domain lookup)

4. **Enable/Disable APIs** using the toggles to control your enrichment flow

5. **Click "Start Enrichment"**:
   - Step 1: Clearbit enriches missing domains
   - Step 2: Multi-tier waterfall enrichment (Apollo → Adapt.io → UpLead → IPQS)
   - Progress tracking shows which step is running

6. **Review enrichment summary**:
   - See how many leads were enriched by each provider
   - View email validation results (if IPQS enabled)
   - Download enriched CSV

## Enrichment Flow Example

```
Lead: John Smith @ apple.com

1. Apollo API call → ✅ Found
   → Email: john.smith@apple.com
   → IPQS validation → valid
   → enrichment_source: apollo
   → ✅ DONE

---

Lead: Jane Doe @ google.com

1. Apollo API call → ❌ Not found
2. Adapt.io API call → ✅ Found
   → Email: jane.doe@google.com
   → IPQS validation → valid
   → enrichment_source: adapt
   → ✅ DONE

---

Lead: Bob Johnson @ microsoft.com

1. Apollo API call → ❌ Not found
2. Adapt.io API call → ❌ Not found
3. UpLead API call → ✅ Found
   → Email: bob.johnson@microsoft.com
   → IPQS validation → valid
   → enrichment_source: uplead
   → ✅ DONE

---

Lead: Alice Williams @ example.com

1. Apollo API call → ❌ Not found
2. Adapt.io API call → ❌ Not found
3. UpLead API call → ❌ Not found
   → enrichment_source: none
   → ✅ DONE (no data)
```

## Rate Limits

### Apollo API
- **Free Plan:** 50/min, 600/day
- **Basic/Pro:** 200/min, 400/hour, 2000/day

### Clearbit API
- **Free:** 600 requests/min (no API key required)

### IPQS API
- **Free Tier:** 5,000 validations/month, ~60/min
- **Paid Plans:** Higher limits

### Adapt.io API
- Varies by plan
- Tool uses conservative 60/min default

All rate limits are automatically handled by the tool.

## Benefits of Waterfall Enrichment

1. **Higher Coverage**: Get data from multiple providers
2. **Cost Optimization**: Only use Adapt.io when Apollo fails
3. **Data Quality**: IPQS validates all emails regardless of source
4. **Transparency**: Know exactly which provider enriched each lead
5. **Automatic Fallback**: No manual intervention needed

## Comparison with Standard Tool

| Feature | Standard Tool | Waterfall Tool |
|---------|--------------|----------------|
| Primary Enrichment | Apollo only | Apollo + Adapt.io fallback |
| Email Validation | IPQS (optional) | IPQS (optional) |
| Domain Discovery | Clearbit | Clearbit |
| Enrichment Source Tracking | No | Yes (`enrichment_source`) |
| Fallback Provider | No | Adapt.io |
| Coverage | Single provider | Multi-provider |

## Tips for Best Results

1. **Always provide company domain** when possible (higher match rates)
2. **Enable IPQS** to validate all enriched emails
3. **Enable Adapt.io** to maximize data coverage
4. **Review `enrichment_source`** to understand data quality
5. **Use debug mode** to troubleshoot API issues

## Troubleshooting

Enable "Show Debug Messages" in the sidebar to see:
- API request payloads for each provider
- API responses and match results
- Which waterfall steps are triggered
- Rate limit information

Common issues:
- **High "none" count**: Verify names and domains are correct
- **Adapt.io not triggering**: Check that Apollo is actually returning no matches
- **API errors**: Verify API keys are correct and have available credits
- **Adapt.io 404 errors**: Ensure you're using the correct API key from adapt.io dashboard

## API Integration Details

### Adapt.io API
- **Search Endpoint**: `POST https://api.adapt.io/v3/contact/search`
- **Fetch Endpoint**: `POST https://api.adapt.io/v3/contact/fetch`
- **Authentication**: Headers with `email` (account email) and `apiKey` (API key)
- **Two-Step Process**:
  1. **Search**: Find contacts matching criteria → returns contact IDs
  2. **Fetch/Purchase**: Get full contact details including email using contact IDs
- **Search payload**:
  ```json
  {
    "firstName": ["First"],
    "lastName": ["Last"],
    "companyDomain": ["example.com"],
    "required": ["EMAIL"],
    "limit": 1
  }
  ```
- **Fetch payload**: `{"contactIds": ["contact_id"]}`
- **Response format**: `{data: [{...contact details...}]}`
- **Rate limits**: 250 requests/min (tool defaults to 60/min for safety)
- **Note**: Each fetch counts as a credit purchase in your Adapt.io account

### UpLead API
- **Endpoint**: `POST https://api.uplead.com/v2/person-search`
- **Authentication**: Header with `Authorization: {api_key}`
- **Request payload**:
  ```json
  {
    "first_name": "First",
    "last_name": "Last",
    "domain": "example.com"
  }
  ```
- **Response format**: `{data: {...contact details...}}`
- **Email handling**: Returns array of `email_addresses` with status; tool selects first Valid or Accept All email
- **Phone handling**: Returns array of `phone_numbers`; tool selects first phone
- **Rate limits**: 500 requests/min (tool defaults to 450/min for safety)
- **Credit system**: One credit per contact with Valid/Accept All email status

## Cost Considerations

The waterfall approach is cost-effective because:
- Each tier is only called when previous tiers fail (not for every lead)
- You only pay each provider for leads the previous providers couldn't find
- Higher success rate means better ROI on enrichment costs

Example:
- Apollo finds 70% of leads (pay Apollo for 70%)
- Adapt.io finds 20% more (pay Adapt.io for 20%)
- UpLead finds 5% more (pay UpLead for 5%)
- Total coverage: 95% with optimized costs
