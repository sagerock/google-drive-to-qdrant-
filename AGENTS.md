# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AWSNA Qdrant AutoUploader is a Python-based automation tool that synchronizes Google Drive documents to Qdrant vector databases. It supports both single-collection (legacy) and multi-collection configurations, enabling independent processing of different document sets to separate Qdrant collections. The tool maintains compatibility with existing Flowise AI bot implementations by preserving exact metadata structure and embedding format.

## Live deployment facts (2026-08-26)

- **Qdrant target is Railway `https://qdrant-production-3533.up.railway.app`** ("Qdrant General").
  The original Qdrant Cloud cluster (`286c6e88…cloud.qdrant.io`) and the interim Railway `108c`
  instance are both deleted. Key = `QDRANT_API_KEY` in `/mnt/d/dev/law-tutor/.env`.
- Runtime config lives ONLY in the GitHub secret `COLLECTIONS_CONFIG` (3 collections:
  `awsna-accreditation` → `awsna_accreditation_auto`, `awsna-renewal` → `awsna_renewal_auto`,
  `sgws` → `sgws_auto`; all `text-embedding-3-small`, 1536-dim, chunk_size 2000 / overlap 200 since 2026-08-26). The Drive service-account key
  is only the `GOOGLE_DRIVE_CREDENTIALS` secret. Regenerate/re-set with `gh secret set`.
- **OpenAI key = GitHub secret `OPENAI_API_KEY`** (copied from vault `op://Jax/OPENAI_API_KEY`), which
  overrides the `openai_api_key` still embedded in `COLLECTIONS_CONFIG` (that one was revoked in the
  2026-10-23 Railway-breach rotation and the 10-25 run got 401 on every chunk). Rotate with
  `op read op://Jax/OPENAI_API_KEY/credential | gh secret set OPENAI_API_KEY`.
- **Qdrant General had no volume until 2026-10-25**, so the 10-23 redeploy wiped every collection.
  A volume now sits at `/qdrant/storage`. If the run says `Collection '<x>_auto' does not exist`,
  recreate it (unnamed vector, 1536, Cosine, `create_collection.py`) and rerun; it rebuilds from Drive.
- Source folders are Sage-owned copies filled nightly by an Apps Script running as
  `ai-bot@awsna.org` ("AWSNA Google Drive Sync", `1QGd-Zx20h_T2E_JL6oFIDQa2hELBON5D`).
- GitHub disables the Sunday cron after 60 days without commits (`disabled_inactivity`); it
  stopped 2025-10-05 and was re-enabled 2026-08-26. Manual run:
  `gh workflow run weekly-upload.yml -f collection=awsna-accreditation` (blank = all three).
- Consumers: Flowise "AWSNA Accreditation Bot" (embedded on community.awsna.org) and the Bot Builder
  twin at aibots.sagerock.com (bot `9f926ab8`). Both read the same collection.

## Development Commands

**Note: This user prefers `python3` and `pip3` commands explicitly**

```bash
# Install dependencies
pip3 install -r requirements.txt

# Run the uploader locally
python3 main.py

# Test Google Drive connection
python3 test_connection.py

# Test individual components (for development)  
python3 -c "from google_drive_handler import GoogleDriveHandler; handler = GoogleDriveHandler()"
```

## Architecture Overview

The project follows a modular, pipeline-based architecture with clear separation of concerns:

### Core Processing Pipeline (main.py:30-149)
1. **Configuration Validation** - Ensures all required environment variables are present
2. **Component Initialization** - Creates instances of all handlers in dependency order
3. **File Discovery** - Fetches file metadata from Google Drive folder(s)
4. **Content Extraction** - Downloads and processes document content 
5. **Document Processing** - Splits into chunks with line-number tracking
6. **Embedding Generation** - Creates 1536-dimensional vectors via OpenAI API
7. **Database Operations** - Clears collection and uploads new vectors
8. **Verification** - Confirms upload success with statistics

### Component Architecture

- **config.py**: Centralized configuration with environment validation and backward compatibility for single/multiple folder IDs
- **google_drive_handler.py**: Google Drive API integration supporting multiple folder processing and recursive subfolder scanning
- **document_processor.py**: LangChain-based text chunking with precise line-number tracking for source attribution
- **embedding_generator.py**: OpenAI API integration with batch processing and retry logic
- **qdrant_manager.py**: Qdrant database operations with collection management and verification
- **main.py**: Orchestration with comprehensive logging and error handling

### Multi-Collection Architecture
The system supports two configuration modes:

**Multi-Collection Mode (JSON Configuration)**:
- Process multiple Google Drive folder sets to different Qdrant collections
- Each collection can have independent: Qdrant hosts, API keys, OpenAI keys, chunk sizes, embedding models
- Configured via `COLLECTIONS_CONFIG` environment variable with JSON format
- Enables multi-tenant scenarios, content segregation, and different processing strategies

**Legacy Single-Collection Mode**:
- Backward compatible with original environment variable configuration
- Supports both single folder (`GOOGLE_DRIVE_FOLDER_ID`) and multi-folder (`GOOGLE_DRIVE_FOLDER_IDS`) processing
- All folders processed to a single Qdrant collection
- Automatically used when `COLLECTIONS_CONFIG` is not set

## Key Technical Details

### Metadata Structure Compatibility
The uploader maintains exact compatibility with Flowise by preserving this structure:
- `content`: The text chunk
- `metadata.source`: Google Drive webViewLink URL
- `metadata.fileId`, `fileName`, `mimeType`, etc.: Google Drive file properties
- `metadata.loc.lines.from/to`: Line range tracking for precise source attribution
- `metadata.totalPages`, `pageIndex`: Document pagination info
- `metadata.driveContext`: Drive location context

### Embedding Configuration
- Model: text-embedding-ada-002 (1536 dimensions)
- Batch processing with configurable chunk sizes
- Retry logic with exponential backoff for API failures
- Zero vectors for empty/failed content to maintain consistency

### Document Processing Strategy
Uses LangChain's RecursiveCharacterTextSplitter with separators `["\n\n", "\n", " ", ""]` to maintain semantic coherence while tracking exact line ranges for each chunk.

## Configuration Options

### Multi-Collection Configuration (JSON Format)
Set `COLLECTIONS_CONFIG` environment variable with JSON configuration (see `collections-config.example.json`):

```json
{
  "collections": [
    {
      "name": "collection-name",
      "folders": ["folder_id_1", "folder_id_2"],
      "qdrant_host": "https://your-qdrant.com",
      "qdrant_api_key": "your-key",
      "qdrant_collection": "collection_name",
      "openai_api_key": "your-openai-key",
      "embedding_model": "text-embedding-ada-002",
      "chunk_size": 1000,
      "chunk_overlap": 200,
      "include_subfolders": true
    }
  ]
}
```

### Legacy Single-Collection Configuration
Required environment variables (see .env.example):
- Google Drive: `GOOGLE_DRIVE_CREDENTIALS_PATH`, `GOOGLE_DRIVE_FOLDER_IDS` (or legacy `GOOGLE_DRIVE_FOLDER_ID`)
- Qdrant: `QDRANT_HOST`, `QDRANT_API_KEY`, `QDRANT_COLLECTION_NAME`  
- OpenAI: `OPENAI_API_KEY`
- Processing: `CHUNK_SIZE` (default: 1000), `CHUNK_OVERLAP` (default: 200)
- Options: `INCLUDE_SUBFOLDERS` (default: true)

## Automation

GitHub Actions workflow (.github/workflows/weekly-upload.yml) runs weekly (Sundays 2 AM UTC) with:
- Python 3.11 runtime
- Dependency caching for faster builds
- Secure credential handling via GitHub Secrets
- Support for both JSON multi-collection config (`COLLECTIONS_CONFIG` secret) and legacy env vars
- Log artifact upload on failures (30-day retention)
- Manual trigger capability via workflow_dispatch
- Automatic fallback to legacy mode if multi-collection config not provided

## Usage Examples

### Multi-Collection Setup
1. Create JSON configuration file or environment variable
2. Set `COLLECTIONS_CONFIG` in environment or GitHub Secrets
3. Run `python3 main.py` - will process all collections sequentially

### Legacy Single-Collection Setup  
1. Set traditional environment variables (`QDRANT_HOST`, `OPENAI_API_KEY`, etc.)
2. Do not set `COLLECTIONS_CONFIG`
3. Run `python3 main.py` - will use legacy single-collection mode

### Collection Processing Flow
Each collection is processed independently with:
- Separate component instances (DocumentProcessor, EmbeddingGenerator, QdrantManager)
- Collection-specific logging with `[collection-name]` prefixes
- Independent success/failure tracking
- Isolated error handling (one collection failure doesn't stop others)

## Error Handling Architecture

All components implement a consistent error handling pattern:
- **Graceful Degradation**: Skip problematic files rather than failing entire process
- **Structured Logging**: Collection-specific logging with clear identification
- **API Resilience**: Retry logic for rate-limited APIs with exponential backoff
- **Validation Gates**: Input validation at each pipeline stage and collection level
- **Resource Cleanup**: Proper cleanup on failures to prevent resource leaks
- **Independent Processing**: Collection failures are isolated from each other
## Retrieval tuning notes (2026-08-26)

- Chunk size 2000/overlap 200 reproduces the original pipeline's chunk counts (accreditation ~644, renewal ~4,135). 1000 doubled them and pushed short slide-deck chunks down the ranking.
- Zero-vector diagnostic: a filtered Qdrant search whose hits all score 0.000 means those points have empty vectors (batch embedding failed). The uploader now logs `ZERO-VECTOR chunks: N of M` and the heartbeat reports degraded.
- The consuming bots' `qdrant_top_k` matters as much as the index: Accreditation bot 9f926ab8 runs 12 (claude-sonnet-5); duplicates from renamed source files (2025 vs 2026 copies) eat top-k slots until the old copies are removed from the sync folder.

## Renewal source = AWSNA's shared drive (2026-11-25)

- The Renewal collection's real source is AWSNA's shared drive **"RENEWAL & Blog Archive"** (`0AN7KOnHN4gJTUk9PVA`),
  kept by Pam (membertracking@awsna.org). Our "RENEWAL & Blog Archive" folder in the sync folder was a ONE-TIME copy
  (2025-08-11) that nothing refreshed, so Fall 2025 and Spring 2026 were missing until Beverly Amico flagged it.
  On 2026-11-25 Jax copied both issues in by hand (sage@ token) and rebuilt: 803 docs / 4,259 points, verified by search.
- Direct connect is ready in code (commit 3414056: shared-drive support, repo variables `FOLDERS_OVERRIDE` and
  `SKIP_SUBFOLDER_PREFIXES`, the latter set to `Complete ` so the full-issue PDF folders are skipped). Remaining step:
  an AWSNA manager of that shared drive adds `python-awsna-google-drive-qdra@sapient-magnet-467418-e1.iam.gserviceaccount.com`
  as Viewer (sage@ is only a viewer, can't share). Then:
  `gh variable set FOLDERS_OVERRIDE --body '{"awsna-renewal":["0AN7KOnHN4gJTUk9PVA"]}'` and
  `gh workflow run weekly-upload.yml -f collection=awsna-renewal`; expect ~803 docs. Zero files found = no access yet
  (the run stops before clearing, so the collection is safe). Blog folder `z_Essentials in Education Blog` is in the drive too.
- **Connected 2026-11-25 (evening):** Pam added the service account as Viewer; `FOLDERS_OVERRIDE` set; first direct run
  read 804 docs / 4,263 points from the shared drive, no zero vectors. New issues Pam uploads reach the bot on the
  Sunday run. Our old copy folder is no longer read for Renewal; hand copies are not needed.

## Accreditation direct connect (asked 2026-11-25)

- Accreditation still reads Sage's "Accreditation - Sync From Here" folder (Hub Accreditation Process, School Workspace,
  Team Workspace, Institute), filled nightly by the ai-bot@awsna.org Apps Script (newest copy 2026-08-28, so it runs).
- Jax asked Siân (accreditation@awsna.org, Sage copied) to add the service account as Viewer on the AWSNA source.
  When she does: find the source folder/drive id, add `"awsna-accreditation":[...]` to `FOLDERS_OVERRIDE` (keep the
  renewal entry), run `gh workflow run weekly-upload.yml -f collection=awsna-accreditation`, and expect roughly the
  same document count as the copy before trusting it.
- **Access confirmed 2026-11-30** (item #5254, run 46542190541, `access-test.yml` + `access_test.py`, read-only, logs counts
  only because the repo is public): the service account is a member of shared drive **"A1. HUB [AWSNA Resource Libraries]"**
  (note the period) and reads "3. Accreditation Process" (top level, 49 files) and its Institute folders. School Workspace
  and Team Workspace are not in that drive: the readable sources are AWSNA-owned My Drive folders (under "Material for the
  Workspace" / "School Workspace"), several same-named copies exist, so pick ids by owner and parent before setting
  `FOLDERS_OVERRIDE` for `awsna-accreditation`. FOLDERS_OVERRIDE not changed yet.
