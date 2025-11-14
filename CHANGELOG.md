# Changelog

All notable changes to the Apollo Bulk Lead Enrichment Tool will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

## [1.5.0] - 2025-11-14

### Added
- **Email Validation with IPQS API**: Automatic email validation after Apollo enrichment
  - Optional IPQS API key configuration in sidebar
  - Validates email deliverability, detects disposable emails, checks fraud scores
  - New output fields:
    - `email_status` - Validation status (valid, invalid, valid_disposable, valid_catch_all, etc.)
    - `email_fraud_score` - Fraud score from 0-100
    - `email_deliverability` - Deliverability rating (high, medium, low)
    - `email_leaked` - Whether email appears in data breaches
  - Intelligent rate limiting for IPQS (60/min default)
  - Real-time validation summary after enrichment
  - Debug mode support for IPQS API calls
- Waterfall enrichment architecture: Clearbit → Apollo → IPQS

### Changed
- **BREAKING: Standardized field names** across both tools to support waterfall enrichment architecture
  - Lead Enrichment Tool changes:
    - `company_domain` → `domain`
    - `phone` → `phone_number`
    - Added: `email_status` (now populated by IPQS validation)
    - Added: `email_fraud_score`, `email_deliverability`, `email_leaked` (IPQS validation fields)
    - Added: `city`, `state`, `country` (location fields)
  - Organization Enrichment Tool changes:
    - `org_name` → `company_name` (standardized)
    - `org_website` → `domain` (standardized)
    - `org_phone` → `phone_number` (standardized)
    - Removed: `org_primary_domain` (merged into `domain`)
    - Added: `city`, `state`, `country` (headquarters location)
- Updated all documentation to reflect standardized field schema

### Added
- Standardized field categories for multi-API waterfall enrichment:
  - **Contact Info:** `first_name`, `last_name`, `email`, `email_status`, `phone_number`
  - **Location:** `city`, `state`, `country`
  - **Professional:** `title`, `linkedin_url`
  - **Company Context:** `company_name`, `domain`
- Organization-specific fields now prefixed with `org_` to distinguish from contact-level data

### Fixed
- **CSV handling for messy input files**:
  - Automatically removes "Unnamed" columns from pandas (caused by trailing commas)
  - Removes completely empty columns
  - Strips whitespace from column names
  - Removes columns with only empty strings
  - Ensures output CSV only contains meaningful columns (no unnamed/empty columns)
- Clean output that only includes mapped input columns and enriched fields

### Improved
- Field naming consistency across both tools
- Easier integration with other enrichment APIs
- Better support for future waterfall enrichment workflows
- CSV import now handles any input format, including files with trailing commas or formatting issues

## [1.4.1] - 2025-11-03

### Fixed
- **Critical: Rate limit handling improvements** in both tools:
  - Only record API calls that aren't rate limited (429 responses)
  - Prevent recording failed calls in rate limit tracking
  - Add retry counter to prevent infinite retry loops (max 3 retries)
  - Better user feedback when rate limits are hit
  - Display wait time and retry count to users
- Improved error messages to include domain/context information

### Improved
- User experience during rate limiting with info/warning messages
- Debug output shows when waiting for rate limits
- More accurate internal rate limit tracking

## [1.4.0] - 2025-11-03

### Added
- **New Tool: Organization Enrichment** (`apollo_org_enrichment.py`)
  - Dedicated tool for enriching company/organization data
  - Uses Apollo's `organizations/enrich` endpoint
  - Returns firmographic data: industry, employee count, founded year, technologies, etc.
  - Integrated Clearbit domain enrichment (same as lead enrichment tool)
  - Column mapping for company_domain and company_name
  - Complete documentation in README_ORG_ENRICHMENT.md
- Separate README for organization enrichment tool
- Updated main README to explain differences between tools

### Changed
- Main README now covers both lead and organization enrichment tools
- Added "Which Tool to Use?" section to help users choose the right tool

## [1.3.0] - 2025-11-03

### Added
- **Clearbit Domain Enrichment**: Automatically enriches missing domains using Clearbit API
- Two-step enrichment process (Clearbit → Apollo) for maximum data completion
- `domain_source` tracking column showing origin of each domain:
  - `original` - From your CSV
  - `clearbit` - Enriched via Clearbit
  - `not_found` - No domain found
- Visual progress tracking for both Clearbit and Apollo enrichment steps
- Automatic domain lookup when company_name is provided but domain is missing
- Debug mode support for Clearbit API calls
- **Clearbit Rate Limiting**: Intelligent rate limiting to respect Clearbit's 600 requests/min limit
- Automatic throttling and waiting when approaching rate limits

### Changed
- Company name field now actively used for domain enrichment (not just stored for future use)
- Enrichment process now runs in two distinct steps with separate spinners
- Enhanced progress messages to show which enrichment step is running

### Improved
- Higher match rates by automatically finding missing domains
- Better data quality with domain source tracking
- User experience with clear two-step process indication
- No additional API key required (Clearbit autocomplete is free)

## [1.2.0] - 2025-11-03

### Added
- Flexible column mapping UI - Upload any CSV format and map columns via dropdown selectors
- Company Name field support for future domain enrichment capabilities
- Column mapping interface with visual selectors for first name, last name, company domain, and company name
- Automatic preservation of all original CSV columns in output
- Support for optional fields (company domain and name can be omitted)

### Changed
- Removed requirement for specific column names in CSV files
- Updated README with examples showing different CSV formats
- Enhanced output to include both original and standardized mapped columns
- Improved validation to only require first name and last name (company domain now recommended but optional)

### Improved
- User experience - more flexible CSV input format
- Documentation with multiple CSV format examples
- Data handling to support missing company domains

## [1.1.0] - 2025-11-02

### Added
- Debug mode toggle in sidebar to show/hide API request and response details
- Comprehensive debug logging for troubleshooting enrichment issues
- New "Features" section in README
- New "Debugging" section in README with troubleshooting guide
- CHANGELOG.md file to track version history

### Changed
- Updated API field name from `organization_domain` to `domain` for better compatibility with Apollo API
- Enhanced error handling with optional debug information
- Improved README documentation with clearer usage instructions

### Fixed
- Fixed dependency installation issues by using `--user` flag
- Improved API payload structure for better match rates
- Added better error messages and debugging capabilities

## [1.0.0] - Initial Release

### Added
- Basic bulk lead enrichment functionality
- CSV upload and download
- Rate limiting for Free and Basic/Pro plans
- Custom rate limit configuration
- Real-time progress tracking
- Batch processing (10 leads per API call)
- Auto-retry on rate limit errors
- Support for enriching: email, title, LinkedIn URL, phone, seniority, departments
