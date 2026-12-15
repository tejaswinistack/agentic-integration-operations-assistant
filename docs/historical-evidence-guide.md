AIOA – Historical Evidence Sources

AIOA uses historical operational logs to help investigate API and integration failures.

The project includes sample logs from API Gateway, Integration Platform and Jenkins. These cover API transactions, gateway policies, runtime logs, integration application logs, Integration Server runtime logs, and Jenkins build and audit records.

The files are maintained under data/api_gateway/, data/integration_platform/ and data/cicd/.

Python readers are used to retrieve relevant records from these files. The retrieved logs are provided to the AIOA agent, which analyses and correlates the information during an investigation.

All mock log files, sample records, monitoring scenarios and mock monitoring service data in this project are AI-generated synthetic examples. They are created for learning and demonstration purposes only and do not represent actual production logs, customer data or live enterprise systems.