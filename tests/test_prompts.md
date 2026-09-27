# SHAPEwarp MCP Integration Test Prompts

## Tool Discovery Tests

### Prompt 1: List All Tools
```
What MCP tools are available from SHAPEwarp? Give me a brief description of each tool including what it does.
```

**Expected Response**: List of 12 tools with descriptions including job management, sync tools, and submit tools.

### Prompt 2: Tool Details
```
Explain how to use the search_shape_profiles tool, including all parameters and what the results look like.
```

**Expected Response**: Detailed explanation of parameters, input files, and output format.

## Sync Tool Tests

### Prompt 3: Basic SHAPE Search
```
Use the search_shape_profiles tool with query_file='examples/data/query.txt' and database_file='examples/data/test.db' with mock results enabled.
```

**Expected Response**: Success status with search results, statistics, and output file path.

### Prompt 4: Database Conversion
```
Convert the database file examples/data/test_db.xml to binary format using convert_database_format.
```

**Expected Response**: Success status with conversion details and output file path.

### Prompt 5: Reactivity Analysis
```
Analyze the reactivity profiles in examples/data/query.txt using analyze_reactivity_profiles with normalize=True and window_size=15.
```

**Expected Response**: Success status with analysis statistics and output files.

### Prompt 6: Error Handling Test
```
Try running search_shape_profiles with a non-existent file '/fake/path.txt' as the query file.
```

**Expected Response**: Error status with clear "File not found" message.

## Submit API Tests

### Prompt 7: Submit Long Task
```
Submit a SHAPE search job using submit_shape_search for examples/data/valid_query.txt against examples/data/test.db with job_name='test_search_job'.
```

**Expected Response**:
```json
{
  "status": "submitted",
  "job_id": "shape_search_valid_query_XXXXX",
  "message": "Job submitted. Use get_job_status('job_id') to check progress."
}
```

### Prompt 8: Check Job Status
```
Check the status of job 'shape_search_valid_query_XXXXX' using get_job_status.
```

**Expected Response**: Job status with timestamps and current status (pending/running/completed).

### Prompt 9: Get Job Results
```
Get the results of job 'shape_search_valid_query_XXXXX' using get_job_result.
```

**Expected Response**:
- If completed: Full results with search matches and statistics
- If not completed: Message indicating job is not finished

### Prompt 10: View Job Logs
```
Show me the last 30 lines of logs for job 'shape_search_valid_query_XXXXX' using get_job_log.
```

**Expected Response**: Log entries showing job execution progress.

### Prompt 11: List All Jobs
```
List all submitted jobs using list_jobs.
```

**Expected Response**: List of all jobs with their IDs, names, and current status.

### Prompt 12: List Completed Jobs Only
```
List only completed jobs using list_jobs with status='completed'.
```

**Expected Response**: Filtered list showing only completed jobs.

### Prompt 13: Cancel Job (if applicable)
```
Submit a new job and then immediately cancel it using cancel_job.
```

**Expected Response**:
1. Job submission confirmation
2. Cancellation confirmation

## Batch Processing Tests

### Prompt 14: Batch Submit
```
Process multiple files in batch using submit_batch_shape_search with input_files=['examples/data/query.txt', 'examples/data/valid_query.txt'] and database_file='examples/data/test.db'.
```

**Expected Response**: Batch job submission with job ID for tracking multiple file processing.

### Prompt 15: Batch Results
```
Check the status and get results from the batch job submitted in Prompt 14.
```

**Expected Response**: Status of batch processing and results for each input file.

## End-to-End Scenarios

### Prompt 16: Full Workflow - Quick Analysis
```
I have RNA sequences with SHAPE reactivity data in examples/data/query.txt. Please:
1. First analyze the reactivity profiles to understand the data
2. Then search for similar structures in examples/data/test.db
3. Finally summarize what you found
```

**Expected Response**:
1. Reactivity analysis results with statistics
2. Search results with matches and scores
3. Summary of findings

### Prompt 17: Database Management Workflow
```
I need to work with the database examples/data/test_db.xml. Please:
1. Convert it to binary format for faster searching
2. Use the converted database to search for matches to examples/data/valid_query.txt
3. Show me the search results
```

**Expected Response**:
1. Database conversion success
2. Search using converted database
3. Search results with matches

### Prompt 18: Long-Running Job Management
```
Submit a database conversion job for examples/data/test_db.xml, then:
1. Check its status every few seconds until it completes
2. When complete, show me the results
3. Then use the converted database for a search
```

**Expected Response**:
1. Job submission confirmation
2. Status updates showing progress
3. Final results when complete
4. Follow-up search using converted database

### Prompt 19: Error Recovery Scenario
```
Submit a job with an invalid input file, then:
1. Check the job status
2. Show me the error log to understand what went wrong
3. Submit a corrected job with a valid file
```

**Expected Response**:
1. Job submission (may succeed or fail at submit time)
2. Error status or failure details
3. Error log showing the specific problem
4. Successful submission with corrected input

### Prompt 20: Comprehensive Analysis
```
I want to do a comprehensive analysis of examples/data/query.txt:
1. Analyze the reactivity profiles with normalization
2. Search for similar structures in the database
3. Convert the database to different formats for archiving
4. Submit all of these as background jobs and track their progress
```

**Expected Response**:
1. Multiple job submissions
2. Job tracking and status updates
3. Results from each analysis type
4. Summary of all findings

## Performance and Edge Case Tests

### Prompt 21: Parameter Validation
```
Test the search_shape_profiles tool with these specific parameters:
- max_reactivity=0.8
- max_align_overlap=0.3
- use_mock=False (if supported)
```

**Expected Response**: Tool execution with custom parameters applied correctly.

### Prompt 22: Output Directory Specification
```
Run analyze_reactivity_profiles on examples/data/query.txt and save the output to a specific directory 'results/custom_analysis'.
```

**Expected Response**: Analysis results saved to the specified directory with confirmation.

### Prompt 23: Configuration File Usage
```
Run convert_database_format with a custom configuration if config files are supported.
```

**Expected Response**: Tool execution using configuration settings.

### Prompt 24: Large File Handling (Simulation)
```
What would happen if I tried to process a very large database file? Can you estimate the performance and recommend whether to use sync or submit API?
```

**Expected Response**: Guidance on tool selection based on file size and processing time estimates.

## Integration Verification Tests

### Prompt 25: Tool Chain Workflow
```
Create a complete analysis pipeline:
1. Use analyze_reactivity_profiles to understand my data
2. Based on the analysis, search for similar structures
3. Export the results in a format suitable for further analysis
4. Show me a summary report of everything that was done
```

**Expected Response**: Complete workflow execution with each step building on the previous one.

### Prompt 26: Multi-format Output Test
```
Process examples/data/query.txt and provide outputs in multiple formats (JSON, CSV, etc.) where supported.
```

**Expected Response**: Results provided in requested formats with file paths.

### Prompt 27: Concurrent Job Management
```
Submit 3 different jobs simultaneously:
1. Database conversion
2. Reactivity analysis
3. SHAPE search
Then track all of them and show me their statuses.
```

**Expected Response**:
1. Three job submissions
2. Concurrent status tracking
3. Results from all jobs when complete

### Prompt 28: Cleanup and Management
```
List all my jobs, cancel any pending ones, and show me only the completed results.
```

**Expected Response**:
1. Complete job list
2. Cancellation confirmations for pending jobs
3. Results from completed jobs only

---

## Quick Reference for Testing

### Valid Test Files:
- `examples/data/query.txt` - Standard RNA sequences with SHAPE data
- `examples/data/valid_query.txt` - Validated query file
- `examples/data/test.db` - Binary database for searching
- `examples/data/test_db.xml` - XML database for conversion

### Invalid Test Files (for error testing):
- `examples/data/query_invalid_base.txt` - Contains invalid nucleotides
- `examples/data/query_invalid_reactivity.txt` - Invalid reactivity values
- `examples/data/query_truncated_sequence.txt` - Incomplete sequence data

### Tool Categories:
- **Job Management**: get_job_status, get_job_result, get_job_log, cancel_job, list_jobs
- **Sync Tools**: search_shape_profiles, convert_database_format, analyze_reactivity_profiles
- **Submit Tools**: submit_shape_search, submit_database_conversion, submit_reactivity_analysis
- **Batch Tools**: submit_batch_shape_search

### Expected Response Times:
- **Sync Tools**: < 1 minute (with mock data)
- **Submit Jobs**: Immediate submission, variable completion time
- **Job Status**: < 5 seconds
- **Error Responses**: < 10 seconds