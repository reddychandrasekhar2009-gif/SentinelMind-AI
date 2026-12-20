import os
import sys
from dotenv import load_dotenv
from hindsight_client import Hindsight

load_dotenv()

API_URL = os.getenv("HINDSIGHT_API_URL")
API_KEY = os.getenv("HINDSIGHT_API_KEY")
BANK_ID = os.getenv("HINDSIGHT_BANK_ID")

if not all([API_URL, API_KEY, BANK_ID]):
    raise ValueError("Check your .env settings")

client = Hindsight(
    base_url=API_URL,
    api_key=API_KEY
)

try:
    # Create the memory bank if needed
    client.create_bank(
        bank_id=BANK_ID,
        name="SentinelMind AI"
    )

    # Save a fictional, reviewed incident
    client.retain(
        bank_id=BANK_ID,
        content=(
            "Demo incident SM-001: "
            "Camera CAM-01, Building A. "
            "A human reviewer confirmed an "
            "unauthorized access alert. "
            "The security team reviewed the alert."
        ),
        context="SentinelMind demonstration"
    )

    print("Incident memory saved!")

    # Retrieve the previous incident
    result = client.recall(
        bank_id=BANK_ID,
        query="What happened in demo incident SM-001?"
    )

    print("\nRetrieved memories:")

    for memory in result.results:
        print("-", memory.text)

    if not result.results:
        raise RuntimeError("Recall returned no results after retain")

except Exception as error:
    print("Hindsight error:", error)
    sys.exit(1)

finally:
    client.close()