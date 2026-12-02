import asyncio
import json
import httpx
import os
from dotenv import load_dotenv

load_dotenv()

URL = os.getenv("URL")
MODEL = os.getenv("MODEL")

prompt = """Extract names entities and keywords from the following text and convert it into JSON-LD. Here is an example of output structure, do not add any comment out of the JSON format and keep the word as they are written in the text :
    {
      "persons": [""],
      "companies": [""]
      "localities": [""],
      "keywords": [""],
    }
    Max 10 words per categories.

    The following explanation gives conditions that have to be checked before selecting a word inside a list. It is not because a word has its first letter capitalized that it is a person but before putting a person inside the list verify that it has one.
    A person must check these conditions :
    - Have the first letter or all letters capitalized
    - Refer to an author, person, ...
    A company must check these conditions :
    - Have the first letter or all letters capitalized
    - Refer to an organization, association, mining industry, ...
    A locality must check these conditions :
    - Have the first letter or all letters capitalized
    - Refer to a country, province, region, locality, city, river, ...
    The text is:
"""

async def extract_keywords(text, client):
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt + text},
                ]
            }
        ],
        "max_tokens": 4096,
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    response = await client.post(URL, json=payload)
    data = response.json()
    choice = data["choices"][0]
    print("Find the original text here to evaluate keywords extraction:\n", text)
    print(choice["message"]["content"])
    return data

async def process(content):
    async with httpx.AsyncClient(timeout=120, limits=httpx.Limits(max_connections=16)) as client:
        tasks = [extract_keywords(obj["text"], client) for obj in content if obj["status"] == "succeed"]

        keywords_list = await asyncio.gather(*tasks, return_exceptions=True)
    # print(keywords_list)
    return keywords_list

if __name__ == "__main__":
    with open("testset/01789_01.json", "r", encoding="utf-8") as f:
        content = f.read()
    content = json.loads(content)
    keywords_list = asyncio.run(process(content))