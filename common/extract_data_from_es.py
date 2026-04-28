import requests
import json
import time
import copy
import datetime
from datetime import date, timedelta
import csv


max_retries = 60
retry_delay = 5

ES_PROJECT_TASK_SEARCH='https://bauchi-hcm.digit.org/kibana-upgrade/api/console/proxy?path=kb-project-task-index-v1%2F_search&method=POST'
ES_SEARCH_URL = ES_PROJECT_TASK_SEARCH
SCROLL_URL = ES_SEARCH_URL + "?scroll=20m"

BASE_URL = "https://bauchi-hcm.digit.org/kibana-upgrade/api/console/proxy"


CHUNK_SIZE = 10000       # ES scroll batch
CSV_BATCH_SIZE = 50000   # records per file

#update cookie
headers = {
    'authority': 'bauchi-hcm.digit.org' ,
    'accept': '*/*' ,
    'accept-language': 'en-GB,en-US;q=0.9,en;q=0.8,pt;q=0.7' ,
    'content-type': 'application/json' ,
    'cookie': 'sid=Fe26.2***rc__tRmQgwNBzwlPrxK2UXOkZQKFVaes5LPk2pZze4KWwzBx4AmPnQklHr_w9QqvVig5OY8Q96Alo6eqjhp3BqMhLx58UhmUDpAeykkbGubS0XoN5tY90YQlgqHqFeAzrDtqSM8Tocmnh0xGmdB8FDru-bj0PFsG1hl83bFwEvlculVOcwzHkqqDsKjRwYHCaaEdSk6V2nAFQmRDTrxCtFXJl227tmwNFIWptg**d6ad7e051637dda97aeaac39da061eb169b24f89997aa6e821fbb7199615c326*FTdiVBH8uJkx-9Alsmwa_PL3viqFu3Sk6IlaSHC-TSI; _ga_2E44ZSYXS7=GS2.1.s1749134303$o2$g0$t1749134303$j60$l0$h0; _ga_V2CPZCVTXQ=GS2.1.s1753167916$o6$g0$t1753167916$j60$l0$h0; _ga=GA1.1.305992250.1744350102; ph_phc_6uWGLuwRLeuG2QJpQsow9MslqI9AcaoFprAlwB2lNux_posthog=%7B%22distinct_id%22%3A%220197bf60-7ed0-7ce0-a4b1-6f03cfc971f9%22%2C%22%24sesid%22%3A%5Bnull%2Cnull%2Cnull%5D%2C%22%24initial_person_info%22%3A%7B%22r%22%3A%22%24direct%22%2C%22u%22%3A%22https%3A%2F%2Funified-dev.digit.org%2Fhealth-ui%2Femployee%22%7D%7D; _ga_3LN58ZJ5KN=GS2.1.s1773639663$o210$g1$t1773639663$j60$l0$h0; _ga_4FTREDCS0G=GS2.1.s1773639663$o210$g1$t1773639663$j60$l0$h0; _ga_FS7DJ7SGKL=GS2.1.s1773639663$o210$g1$t1773639663$j60$l0$h0; _ga_EHCDQF6VQ5=GS2.1.s1773639663$o210$g1$t1773639663$j60$l0$h0; _ga_CPTNT726R6=GS2.1.s1773639663$o77$g0$t1773639663$j60$l0$h0; _clck=14e9c31%5E2%5Eg4e%5E0%5E2022; _ga_SWNFWJXDJM=GS2.1.s1773643425$o3$g1$t1773644547$j60$l0$h0' ,
    'kbn-build-number': '68203' ,
    'kbn-version': '8.11.1' ,
    'origin': 'https://bauchi-hcm.digit.org' ,
    'referer': 'https://bauchi-hcm.digit.org/kibana-upgrade/app/dev_tools' ,
    'sec-ch-ua': '"Chromium";v="122", "Not(A:Brand";v="24", "Google Chrome";v="122"' ,
    'sec-ch-ua-mobile': '?0' ,
    'sec-ch-ua-platform': '"macOS"' ,
    'sec-fetch-dest': 'empty' ,
    'sec-fetch-mode': 'cors' ,
    'sec-fetch-site': 'same-origin' ,
    'user-agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36' ,
    'x-elastic-internal-origin': 'Kibana' ,
    'x-kbn-context': '%7B%22type%22%3A%22application%22%2C%22name%22%3A%22dev_tools%22%2C%22url%22%3A%22%2Fkibana-upgrade%2Fapp%2Fdev_tools%22%7D'
    }


# def get_resp(url, data, es=False):
#     failed = False
#     for _ in range(max_retries):
#         if failed:
#             print(_, f" retry count where max retry count is {max_retries}")
#         try:
#             if es:
#                 response = requests.post(url, data=json.dumps(data), headers={"Content-Type": "application/json", "Authorization": "Basic ZWxhc3RpYzpTUTAwTmNrZ2ZnTms3VkZISE9ZbFRYSk0="}, verify=False)
#             else:
#                 response = requests.post(url, data=json.dumps(data), headers={"Content-Type": "application/json"})
            
#             if response.status_code == 200:
#                 print(response)
#                 return response
#             print(response.json())
#         except requests.exceptions.ConnectionError:
#             print(f"Connection error. Retrying in {retry_delay} seconds...")
#             print(f"Retrying connecting to {url}")
#             failed = True
#         time.sleep(retry_delay)


def scroll_batch(scroll_id):
    url = "https://bauchi-hcm.digit.org/kibana-upgrade/api/console/proxy"

    params = {
        "path": "_search/scroll",
        "method": "POST"
    }

    response = requests.post(
        url,
        params=params,
        headers=headers,
        data=json.dumps({
            "scroll": "20m",
            "scroll_id": scroll_id
        })
    )

    response.raise_for_status()
    return response.json()


def write_to_csv(file_index, rows):
    filename = f"project_task_data_{file_index}.csv"

    with open(filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "id", "lga", "ward", "healthFacility", "community",
                "administrationStatus", "productName", "taskType",
                "userName", "createdTime",
                "latitude", "longitude", "locationAccuracy",
                "clientReferenceId", "doseIndex",
                "uniqueBeneficiaryId", "cycleIndex", "timestamp"
            ]
        )

        writer.writeheader()
        writer.writerows(rows)


def extract_fields(hit):
    src = hit.get("_source", {}).get("Data", {})
    id = hit.get("_id")
    boundary = src.get("boundaryHierarchy", {})
    additional = src.get("additionalDetails", {})
    geo = src.get("geoPoint", [])
    print(geo)

    return {
        "id" : id,
        "lga": boundary.get("lga"),
        "ward": boundary.get("ward"),
        "healthFacility": boundary.get("healthFacility"),
        "community": boundary.get("community"),

        "administrationStatus": src.get("administrationStatus"),
        "productName": src.get("productName"),
        "taskType": src.get("taskType"),
        "userName": src.get("userName"),
        "createdTime": src.get("createdTime"),

        "latitude": geo[0] if isinstance(geo, list) and len(geo) >= 2 else None,
        "longitude": geo[1] if isinstance(geo, list) and len(geo) >= 2 else None,

        "locationAccuracy": src.get("locationAccuracy"),

        "clientReferenceId": src.get("clientReferenceId"),
        "doseIndex": additional.get("doseIndex"),

        # ⚠️ handle both possible spellings safely
        "uniqueBeneficiaryId": src.get("uniqueBeneficiaryId") or src.get("uniqueBeneficiaryID"),

        "cycleIndex": additional.get("cycleIndex"),

        # ES timestamp field
        "timestamp": src.get("@timestamp")
    }


def get_all_tasks():
    buffer = []
    file_index = 1
    total_count = 0

    query = {
        "size": CHUNK_SIZE,
        "_source": [
            "Data.boundaryHierarchy.lga",
            "Data.boundaryHierarchy.ward",
            "Data.boundaryHierarchy.healthFacility",
            "Data.boundaryHierarchy.community",
            "Data.administrationStatus",
            "Data.productName",
            "Data.taskType",
            "Data.userName",
            "Data.createdTime",
            "Data.geoPoint",
            "Data.locationAccuracy",
            "Data.clientReferenceId",
            "Data.additionalDetails.doseIndex",
            "Data.uniqueBeneficiaryId",
            "Data.uniqueBeneficiaryID",
            "Data.additionalDetails.cycleIndex",
            "Data.@timestamp"
        ],
        "query": {
            "bool": {
                "must": [
                    {
                        "term": {
                            "Data.projectTypeId.keyword": "644c4356-5214-11ee-be56-0242ac120002"
                        }
                    }
                ]
            }
        },
        "sort": [
            {
                "Data.@timestamp": "desc"
            }
        ]
    }

    # 🔹 Initial search
    initial_url = "https://bauchi-hcm.digit.org/kibana-upgrade/api/console/proxy"

    params = {
        "path": "kb-project-task-index-v1/_search?scroll=20m",
        "method": "POST"
    }

    response = requests.post(
        initial_url,
        params=params,
        headers=headers,
        data=json.dumps(query)   
    )

    response.raise_for_status()
    response = response.json()

    # print(response)

    if "_scroll_id" not in response:
        print("ERROR RESPONSE:")
        print(json.dumps(response, indent=2))
        raise Exception("Scroll ID missing")

    scroll_id = response["_scroll_id"]
    hits = response["hits"]["hits"]

    print(f"Initial fetch: {len(hits)}")

    while hits:
        for hit in hits:
            buffer.append(extract_fields(hit))

            if len(buffer) >= CSV_BATCH_SIZE:
                print(f"Writing {len(buffer)} records to file {file_index}")
                write_to_csv(file_index, buffer)
                buffer = []
                file_index += 1

        total_count += len(hits)

        response = scroll_batch(scroll_id)
        scroll_id = response["_scroll_id"]
        hits = response["hits"]["hits"]

        print(f"Fetched batch: {len(hits)} | Total so far: {total_count}")

    # 🔹 Write remaining
    if buffer:
        print(f"Writing remaining {len(buffer)} records to file {file_index}")
        write_to_csv(file_index, buffer)

    print(f"Total documents processed: {total_count}")


# 🔹 Run
get_all_tasks()