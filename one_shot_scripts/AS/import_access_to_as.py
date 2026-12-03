import psycopg2
import yaml
import numpy as np
import pandas as pd
import warnings
import requests
import json
import time
import os
from datetime import datetime
from dotenv import load_dotenv
from one_shot_scripts.utils import clean_repo, load_template, post_request, accept_children, pluralize, add_custom_fields_to_archival_object

warnings.filterwarnings("ignore")

load_dotenv()

URL_API = os.getenv("URL_API")
AUTH_API = os.getenv("AUTH_API")
REPOSITORY_ID = os.getenv("REPOSITORY_ID")
REPOSITORY_ENDPOINT = os.getenv("REPOSITORY_ENDPOINT")

def get_auth_token():
    auth_url = URL_API + AUTH_API
    resp = requests.post(auth_url, json={})
    resp_json = json.loads(resp.text)
    auth_token = resp_json["session"]
    return auth_token

def print_resp(resp):
    tmp = json.loads(resp.text)
    json_formatted_str = json.dumps(tmp, indent=4)
    # print(json_formatted_str)

def import_subjects(auth_token, url, series, subject_type):
    i = 0
    subjects_ids = []
    subjects_uris = []
    subjects_titles = []

    print("Total subjects to create: ", len(series))
    while i < len(series):
        if i % 50 == 0:
            print("Number of subjects imported: ", i)
        subject_name = series.iloc[i]
        if isinstance(subject_name, str) and subject_name:
            data = load_template("api_subject.json")
            data["terms"][0]["term"] = subject_type
            data["terms"][1]["term"] = subject_name
            resp = requests.post(url, headers={"X-ArchivesSpace-Session": auth_token}, json=data)
            print_resp(resp)
            subjects_ids.append(json.loads(resp.text)["id"])
            subjects_uris.append(json.loads(resp.text)["uri"])
            subjects_titles.append(subject_name)
        i += 1
    df = pd.DataFrame({
        "title": subjects_titles,
        "id": subjects_ids,
        "uri": subjects_uris
    })
    df["type"] = subject_type
    return df

def import_agents(auth_token, url, series, agent_type, json_type, name_json_type):
    i = 0
    agents_ids = []
    agents_uris = []
    agents_titles = []

    print("Total agents to create: ", len(series))
    while i < len(series):
        if i % 50 == 0:
            print("Number of agents imported: ", i)
        agent_name = series.iloc[i]
        if isinstance(agent_name, str) and agent_name:
            data = load_template("api_agent.json")
            data["json_model_type"] = json_type
            data["agent_type"] = json_type
            data["names"][0]["json_model_type"] = name_json_type
            data["display_name"]["json_model_type"] = name_json_type
            data["title"] = agent_name
            data["names"][0]["primary_name"] = agent_name
            data["names"][0]["sort_name"] = agent_name
            data["display_name"]["primary_name"] = agent_name
            resp = post_request(url, auth_token, data)
            print_resp(resp)
            agents_ids.append(json.loads(resp.text)["id"])
            agents_uris.append(json.loads(resp.text)["uri"])
            agents_titles.append(agent_name)
        i += 1
    df = pd.DataFrame({
        "title": agents_titles,
        "id": agents_ids,
        "uri": agents_uris
    })
    df["type"] = agent_type
    return df

def import_collections(auth_token, url, df):
    i = 0
    collections_comp_ids = []
    collections_ids = []
    collections_uris = []
    while i < len(df) :
        if i % 100 == 0:
            print("Number of resources imported: ", i)
        data = load_template("api_resource.json")
        data["dates"][0]["begin"] = datetime.today().strftime("%Y-%m-%d")
        title = df.loc[i, "title"]
        data["title"] = title if isinstance(title, str) and not pd.isna(title) else "Untitled"
        data["id_0"] = str(df.loc[i, "folder_number"])
        collections_comp_ids.append(data["id_0"])

        for field in series_custom_fields_cols:
            data[pluralize(field)] = add_custom_fields_to_archival_object(df, i, field)

        resp = post_request(url + "/resources", auth_token, data)
        print_resp(resp)
        collections_ids.append(json.loads(resp.text)["id"])
        collections_uris.append(json.loads(resp.text)["uri"])
        i += 1
    df["res_comp_id"] = pd.Series(collections_comp_ids)
    df["res_id"] = pd.Series(collections_ids)
    df["uri"] = pd.Series(collections_uris)
    return df

def import_folders(auth_token, url, df):
    i = 0
    folders_comp_ids = []
    folders_ids = []

    if df["folder_number"].unique()[0] % 100 == 0:
        print("Number of resources that already has archival objects imported: ", df["folder_number"].unique()[0])
    while i < len(df):
        data = load_template("archival_object.json")

        # Adding mandatory fields
        data["component_id"] = str(df.loc[i, "res_comp_id"])+"-"+str(df.loc[i, "subfolder_number"])
        folders_comp_ids.append(data["component_id"])
        title = df.loc[i, "ancillary"]
        data["title"] = title if isinstance(title, str) and not pd.isna(title) else "Untitled"
        data["level"] = "series"
        data["resource"]["ref"] = df.loc[i, "uri"]

        year_low = df.loc[i, "year_low"]
        year_high = df.loc[i, "year_high"]
        if isinstance(year_low, np.int64) and not pd.isna(year_low) and isinstance(year_high, np.int64) and not pd.isna(year_high):
            data["dates"] = [
                {
                    "jsonmodel_type": "date",
                    "date_type": "inclusive",
                    "label": "creation",
                    "begin": str(year_low),
                    "end": str(year_high)
                }
            ]

        support = df.loc[i, "support"]
        if isinstance(support, str) and not pd.isna(support):
            data["extents"] = [{"portion": "whole", "number": "1", "extent_type": "sheets", "container_summary": support}]

        # Linking subjects to archival objects
        subject_ids = df.loc[i, "series_subject_ids"]
        if isinstance(subject_ids, list) and subject_ids:
            data["subjects"] = [{"ref": f"/subjects/{sid}"} for sid in subject_ids]

        # Linking agents to archival objects
        person_ids = df.loc[i, "series_person_ids"]
        
        if isinstance(person_ids, list) and person_ids:
            data["linked_agents"] = [
                {
                    "role": "creator",
                    "terms": [],
                    "ref": f"/agents/people/{pid}"
                }
                for pid in person_ids
            ]

        corporate_ids = df.loc[i, "series_corporate_ids"]
        if isinstance(corporate_ids, list) and corporate_ids:
            data["linked_agents"].extend(
                {
                    "role": "source",
                    "terms": [],
                    "ref": f"/agents/corporate_entities/{cid}"
                }
                for cid in corporate_ids
            )

        for field in file_custom_fields_cols + item_custom_fields_cols:
            data[pluralize(field)] = add_custom_fields_to_archival_object(df, i, field)

        resp = post_request(url + "/archival_objects", auth_token, data)
        print_resp(resp)
        folders_ids.append(json.loads(resp.text)["id"])
        i += 1
    df["series_comp_id"] = pd.Series(folders_comp_ids)
    df["series_id"] = pd.Series(folders_ids)
    return df

def import_subfolders(auth_token, url, df, series_id):
    i = 0
    subfolders_comp_ids = []
    subfolders_ids = []
    subfolders_uris = []
    print("Folder number", df["folder_number"].unique())
    while i < len(df):
        data = load_template("archival_object.json")

        # Adding mandatory fields
        data["component_id"] = str(df.loc[i, "series_comp_id"])+"-"+str(df.loc[i, "subfolder_number"])
        subfolders_comp_ids.append(data["component_id"])
        title = df.loc[i, "ancillary"]
        data["title"] = "No title" if pd.isna(title) else title
        data["level"] = "file"
        data["resource"]["ref"] = df.loc[i, "uri"]

        support = df.loc[i, "support"]
        data["extents"] = (
            [] if pd.isna(support)
            else [{"portion": "whole", "number": "1", "extent_type": "sheets", "container_summary": support}]
        )

        for field in file_custom_fields_cols:
            data[pluralize(field)] = add_custom_fields_to_archival_object(df, i, field)

        # Linking subjects to archival objects
        subject_ids = df.loc[i, "file_subject_ids"]
        if isinstance(subject_ids, list) and subject_ids:
            data["subjects"] = [{"ref": f"/subjects/{sid}"} for sid in subject_ids]

        resp = post_request(url + "/archival_objects", auth_token, data)
        print_resp(resp)
        subfolders_ids.append(json.loads(resp.text)["id"])
        subfolders_uris.append(json.loads(resp.text)["uri"])
        i += 1
    resp = accept_children(url, auth_token, str(series_id), subfolders_uris)
    print_resp(resp)
    df["file_comp_id"] = pd.Series(subfolders_comp_ids)
    df["file_id"] = pd.Series(subfolders_ids)
    return df

def import_subsubfolders(auth_token, url, df, file_id):
    i = 0
    subsubfolders_comp_ids = []
    subsubfolders_ids = []
    subsubfolders_uris =[]

    while i < len(df):
        data = load_template("archival_object.json")

        # Adding mandatory fields
        data["component_id"] = str(df.loc[i, "file_comp_id"]) + "-" + str(df.loc[i, "subsubfolder_number"])
        subsubfolders_comp_ids.append(data["component_id"])
        data["title"] = "Automatically added."
        data["level"] = "item"
        data["resource"]["ref"] = df.loc[i, "uri"]

        year_low = df.loc[i, "year_low"]
        year_high = df.loc[i, "year_high"]
        if not pd.isna(year_low) and not pd.isna(year_high):
            year_low = year_high if year_low == 0 else year_low
            year_high = year_low if year_high == 0 else year_high
            if isinstance(year_low, np.int64) and isinstance(year_high, np.int64):
                data["dates"] = [
                    {
                        "jsonmodel_type": "date",
                        "date_type": "inclusive",
                        "label": "creation",
                        "begin": str(year_low),
                        "end": str(year_high)
                    }
                ]

        for field in item_custom_fields_cols:
            data[pluralize(field)] = add_custom_fields_to_archival_object(df, i, field)

        # Linking agents to archival objects
        person_ids = df.loc[i, "item_person_ids"]
        if isinstance(person_ids, list) and person_ids:
            data["linked_agents"] = [
                {
                    "role": "creator",
                    "terms": [],
                    "ref": f"/agents/people/{pid}"
                }
                for pid in person_ids
            ]
        corporate_ids = df.loc[i, "item_corporate_ids"]
        if isinstance(corporate_ids, list) and corporate_ids:
            data["linked_agents"].extend(
                {
                    "role": "source",
                    "terms": [],
                    "ref": f"/agents/corporate_entities/{cid}"
                }
                for cid in corporate_ids
            )

        resp = post_request(url + "/archival_objects", auth_token, data)
        print_resp(resp)
        subsubfolders_ids.append(json.loads(resp.text)["id"])
        subsubfolders_uris.append(json.loads(resp.text)["uri"])
        i += 1
    resp = accept_children(url, auth_token, str(file_id), subsubfolders_uris)
    print_resp(resp)
    df["item_comp_ids"] = pd.Series(subsubfolders_comp_ids)
    df["item_id"] = pd.Series(subsubfolders_ids)
    return df

with open("../db.yml", "r") as f:
    data = yaml.load(f, Loader=yaml.SafeLoader)
db = data["LOC"]
con = psycopg2.connect(db)

series_cols = ["folder_number", "title", "title_level", "internal_location", "archive_number", "collection_type"]
file_cols = ["folder_number", "subfolder_number", "ancillary", "support",
                "coordinate", "deposit_name", "region",
                "numfrom_sample", "numto_sample", "scale", "disciplines", "sample_disciplines", "document_type", "sample"]
item_cols = ["author_name", "year_low", "year_high", "company_name", "square_degree", "country", "commodity"]
series_custom_fields_cols = ["title_level", "internal_location", "archive_number", "collection_type"]
file_custom_fields_cols = ["region", "coordinate", "deposit_name", "numfrom_sample", "numto_sample", "scale", "sample"]
item_custom_fields_cols = ["commodity", "square_degree", "country"]
folder_ids = [1789, 1796, 1793, 1794, 1795, 1790, 1788, 1787, 1786, 1798, 1799, 1800, 1802, 1803, 1804, 1805, 1806, 1807, 1808, 1809, 1810, 1811]

with (psycopg2.connect(db) as con):
    with con.cursor() as cur:
        # Get Access data
        start = time.time()
        access_df = pd.read_sql("""
            SELECT deptid, refid, infoarchives_extend, numarchive, internallocation, reftitle, title, ancillary, 
            geology, geochemistry, geophysics, exploration, production, reserves, exploitation,
            processing, management, report, drillingcores, maps, paleontology, sedimentology, 
            economy, sample, sgeology, smineralogy, spaleontology, sconcentre, yearlow, yearhigh, 
            support, sqdegree, region, nameauthor, namecompany, commodity, coordinate, namedeposit, numfrom_samples, numto_samples, scale, country
	        FROM public.mv_main_table_all_normalized
	    """, con)

        col_names = {
            "refid":"folder_number", "infoarchives_extend":"subfolder_number", "deptid":"collection_type",
            "numarchive":"archive_number", "internallocation":"internal_location", "reftitle":"title_level",
            "yearlow":"year_low", "yearhigh":"year_high", "sqdegree":"square_degree", "nameauthor":"author_name",
            "namecompany":"company_name", "namedeposit":"deposit_name", "numfrom_samples":"numfrom_sample",
            "numto_samples":"numto_sample"
        }

        # Cleaning Access
        cleaned_access_df = access_df.rename(columns=col_names)

        # Checking variable types
        for col in ["folder_number", "subfolder_number", "title_level", "year_low", "year_high"]:
            cleaned_access_df[col] = cleaned_access_df[col].astype("Int64")
        for col in ["geology", "geochemistry", "geophysics", "exploration", "production", "reserves", "exploitation", "processing", "management", "drillingcores", "paleontology", "sedimentology", "economy", "sgeology", "smineralogy", "spaleontology", "sconcentre", "maps", "report"]:
            cleaned_access_df[col] = cleaned_access_df[col].astype(bool)

        # Handling NA values
        cleaned_access_df["title"] = cleaned_access_df["title"].fillna("Untitled")
        cleaned_access_df["ancillary"] = cleaned_access_df["ancillary"].fillna("Untitled")
        cleaned_access_df["year_low"] = cleaned_access_df["year_low"].fillna(0)
        cleaned_access_df["year_high"] = cleaned_access_df["year_high"].fillna(0)

        # Creating new columns
        discipline_cols = ["geology", "geochemistry", "geophysics", "exploration", "production", "reserves",
                           "exploitation", "processing", "management", "drillingcores", "paleontology",
                           "sedimentology", "economy"]
        sample_disciplines_cols = ["sgeology", "smineralogy", "spaleontology", "sconcentre"]
        document_type_cols = ["maps", "report"]
        cleaned_access_df["disciplines"] = cleaned_access_df[discipline_cols].dot(
            pd.Index(discipline_cols) + ";").str.rstrip(";").replace("", np.nan)
        cleaned_access_df["sample_disciplines"] = cleaned_access_df[sample_disciplines_cols].dot(
            pd.Index(sample_disciplines_cols) + ";").str.rstrip(";").replace("", np.nan)
        cleaned_access_df["document_type"] = cleaned_access_df[document_type_cols].dot(
            pd.Index(document_type_cols) + ";").str.rstrip(";").replace("", np.nan)

        # Dropping useless columns
        cleaned_access_df = cleaned_access_df.drop(
            columns=discipline_cols + sample_disciplines_cols + document_type_cols)

        # Checking integrity
        cleaned_access_df.loc[cleaned_access_df["year_low"] > cleaned_access_df["year_high"], "year_high"] = cleaned_access_df["year_low"]
        cleaned_access_df.loc[cleaned_access_df["year_low"] == 0, "year_low"] = cleaned_access_df["year_high"]
        cleaned_access_df.loc[cleaned_access_df["year_high"] == 0, "year_high"] = cleaned_access_df["year_low"]

        # Trimming whitespaces
        str_cols = cleaned_access_df.select_dtypes(include=str).columns
        for col in str_cols:
            cleaned_access_df[col] = cleaned_access_df[col].str.strip().str.replace(r'\s*;\s*', ';', regex=True)

        print(len(cleaned_access_df))
        cleaned_access_df.to_excel("cleaned_access.xlsx")

        # API connection
        auth_token = get_auth_token()

        print("Cleaning repository...")
        clean_repo(auth_token, URL_API, REPOSITORY_ENDPOINT)

        print("Creating subjects...")
        # Creating subjects
        api_endpoint = "/subjects"
        subjects_df = pd.DataFrame()
        for col in ["disciplines", "sample_disciplines", "document_type"]:
            imported_subjects_series = cleaned_access_df[col].str.split(";").explode().drop_duplicates().dropna().reset_index(drop=True)
            subjects_df = pd.concat([subjects_df, import_subjects(auth_token, URL_API + api_endpoint, imported_subjects_series, col)])

        print("Creating agents...")
        # Creating person agents
        api_endpoint = "/agents/people"
        authors_series = cleaned_access_df["author_name"].str.split(";").explode().drop_duplicates().dropna().reset_index(drop=True)
        imported_authors_df = import_agents(auth_token, URL_API + api_endpoint, authors_series, "author_name", "agent_person", "name_person")

        # Creating corporate entities agents
        api_endpoint = "/agents/corporate_entities"
        companies_series = cleaned_access_df["company_name"].str.split(";").explode().drop_duplicates().dropna().reset_index(drop=True)
        imported_companies_df = import_agents(auth_token, URL_API + api_endpoint, companies_series, "company_name", "agent_corporate_entity", "name_corporate_entity")
        
        agents_df = pd.concat([imported_authors_df, imported_companies_df])

        print("Creating resources and archival objects...")
        # Creating resources and archival objects
        # Keep only cols related to his own level of description
        # collections_df = pd.DataFrame(cleaned_access_df["archive_number"].drop_duplicates().reset_index(drop=True))
        # Import collections
        # import_resource_df = import_collections(auth_token, URL_API + REPOSITORY_ENDPOINT, collections_df)

        folders_df = cleaned_access_df[series_cols].drop_duplicates().reset_index(
            drop=True)

        import_resource_df = import_collections(auth_token, URL_API + REPOSITORY_ENDPOINT, folders_df)
        # Merge the df from the import function with the next df we want to import, in order to get the ID of the resource to which the object will be attached
        # series_df = folders_df.merge(import_resource_df[["archive_number", "res_id", "res_comp_id", "uri"]], on="archive_number", how="inner")

        subfolders_df = cleaned_access_df[file_cols + item_cols]
        series_df = subfolders_df.merge(import_resource_df[["folder_number", "res_id", "res_comp_id", "uri"]],
                                     on="folder_number", how="inner")
        # subsubfolders_df = cleaned_access_df[item_cols]

        for res_id in series_df["res_id"].unique():
            # Import folders
            # import_series_df = import_folders(auth_token, URL_API + REPOSITORY_ENDPOINT, series_df[series_df["res_id"]==res_id].reset_index(drop=True))
            arch_to_import_df = series_df[series_df["res_id"] == res_id].reset_index(drop=True)

            # arch_to_import_df["series_subject_ids"] = get_foreign_objects(arch_to_import_df, subjects_df[
            #     subjects_df["type"].isin(["disciplines", "sample_disciplines", "document_type"])],
            #                                                   ["disciplines", "sample_disciplines", "document_type"],
            #                                                   "subject")

            subjects_ids_df = pd.concat([
                arch_to_import_df[["folder_number", "subfolder_number", col]].rename(columns={col: "subject"})
                for col in ["disciplines", "sample_disciplines", "document_type"]
            ])

            subjects_ids_df['subject'] = subjects_ids_df['subject'].fillna('').str.split(';')
            subjects_ids_df = subjects_ids_df.explode('subject')
            subjects_ids_df['subject'] = subjects_ids_df['subject'].str.strip()
            subjects_ids_df = subjects_ids_df[subjects_ids_df['subject'] != '']

            subjects_ids_df = subjects_ids_df.merge(subjects_df, left_on='subject', right_on='title', how='inner')
            subjects_ids_df = subjects_ids_df[subjects_ids_df['id'].notna()]
            subjects_ids_df['id'] = subjects_ids_df['id'].astype('Int64')
            subjects_ids_df = subjects_ids_df.groupby(["folder_number", "subfolder_number"], as_index=False)["id"].agg(
                list)

            arch_to_import_df = arch_to_import_df.merge(subjects_ids_df, on=["folder_number", "subfolder_number"],
                                                        how="left").rename(columns={"id": "series_subject_ids"})

            # arch_to_import_df["series_person_ids"] = get_foreign_objects(arch_to_import_df, agents_df[agents_df["type"] == "author_name"],
            #                                                  ["author_name"], "agent")

            authors_ids_df =  arch_to_import_df[["folder_number", "subfolder_number", "author_name"]]
            authors_ids_df['author_name'] = authors_ids_df['author_name'].fillna("").str.split(";")
            authors_ids_df = authors_ids_df.explode("author_name")
            authors_df = agents_df[agents_df["type"] == "author_name"][["id", "title"]]
            authors_ids_df = authors_ids_df.merge(authors_df, left_on='author_name', right_on='title', how='inner')
            authors_ids_df = authors_ids_df[authors_ids_df['id'].notna()]
            authors_ids_df['id'] = authors_ids_df['id'].astype('Int64')
            authors_ids_df = authors_ids_df.groupby(["folder_number", "subfolder_number"], as_index=False)["id"].agg(
                list)
            arch_to_import_df = arch_to_import_df.merge(authors_ids_df, on=["folder_number", "subfolder_number"], how="left").rename(columns={"id": "series_person_ids"})

            companies_ids_df = arch_to_import_df[["folder_number", "subfolder_number", "company_name"]]
            companies_ids_df['company_name'] = companies_ids_df['company_name'].fillna("").str.split(";")
            companies_ids_df = companies_ids_df.explode("company_name")
            authors_df = agents_df[agents_df["type"] == "company_name"][["id", "title"]]
            companies_ids_df = companies_ids_df.merge(authors_df, left_on='company_name', right_on='title', how='inner')
            companies_ids_df = companies_ids_df[companies_ids_df['id'].notna()]
            companies_ids_df['id'] = companies_ids_df['id'].astype('Int64')
            companies_ids_df = companies_ids_df.groupby(["folder_number", "subfolder_number"], as_index=False)[
                "id"].agg(list)
            arch_to_import_df = arch_to_import_df.merge(companies_ids_df, on=["folder_number", "subfolder_number"],
                                                        how="left").rename(columns={"id": "series_corporate_ids"})

            # arch_to_import_df["series_corporate_ids"] = get_foreign_objects(arch_to_import_df, agents_df[agents_df["type"] == "company_name"],
            #                                                     ["company_name"], "agent")

            import_series_df = import_folders(auth_token, URL_API + REPOSITORY_ENDPOINT,
                                              arch_to_import_df)

            # file_df = subfolders_df.merge(import_series_df[["archive_number", "folder_number", "series_id", "series_comp_id", "uri"]], on=["archive_number", "folder_number"], how="inner")
            # # Get the ID of the foreign objects (subject, agent or custom fields) that the current object belongs to
            # file_df["file_subject_ids"] = get_foreign_objects(file_df, subjects_df[subjects_df["type"].isin(["disciplines", "sample_disciplines", "document_type"])], ["disciplines", "sample_disciplines", "document_type"], "subject")
            #
            # for series_id in file_df["series_id"].unique():
            #    # Import subfolders
            #     import_file_df = import_subfolders(auth_token, URL_API + REPOSITORY_ENDPOINT, file_df[file_df["series_id"]==series_id].reset_index(drop=True), series_id)
            #
            #     item_df = subsubfolders_df.merge(import_file_df[["archive_number", "folder_number", "subfolder_number", "file_id", "file_comp_id", "uri"]], on=["archive_number", "folder_number", "subfolder_number"], how="inner")
            #     item_df["item_person_ids"] = get_foreign_objects(item_df, agents_df[agents_df["type"] == "author_name"],["author_name"], "agent")
            #     item_df["item_corporate_ids"] = get_foreign_objects(item_df, agents_df[agents_df["type"] == "company_name"], ["company_name"], "agent")
            #
            #     for file_id in item_df["file_id"].unique():
            #        # Import subsubfolders
            #         import_item_df = import_subsubfolders(auth_token, URL_API + REPOSITORY_ENDPOINT, item_df[item_df["file_id"]==file_id].reset_index(drop=True), file_id)
        print("Runtime in seconds: ", time.time()-start)