import numpy as np
import pandas as pd
import requests
import json

custom_fields_cols = ["region", "commodity", "square_degree", "internal_location", "archive_number", "collection_type", "title_level", "coordinate", "deposit_name", "numfrom_sample", "numto_sample", "scale", "sample", "country"]

def add_custom_fields_to_archival_object(df, i, field):
    """Linking custom fields to archival objects"""
    obj_list = []
    field_values = df.loc[i, field]
    if isinstance(field_values, str) and field_values:
        field_values_list = field_values.split(";")
        obj_list = [{"value": value} for value in field_values_list]
    elif isinstance(field_values, np.int64) and field_values:
        obj_list = [{"value": str(field_values)}]
    elif isinstance(field_values, list) and field_values:
        obj_list = [{"value": str(value)} for value in field_values if value]
    return obj_list

def pluralize(word):
    if word.endswith('y'):
        return word[:-1] + 'ies'
    return word + 's'

def agg_ids(series):
    return [int(float(val)) for val in series.unique() if pd.notna(val)]

def get_foreign_objects(df, fo_df, cols, type):
    tmp = None

    for col in cols:
        if df[col].isna().all():
            continue
        df[col] = df[col].str.split(";")
        ids_df = (
            df
            .explode(col)
            .merge(fo_df[fo_df["type"] == col][["id", "title"]].rename(
                columns={"id": type+"_id", "title": col}), on=col, how="left")
            .groupby(["folder_number", "subfolder_number"], as_index=False)[type+"_id"]
            .agg(agg_ids).rename(columns={type+"_id": col + "_ids"})
        )
        if tmp is None:
            tmp = ids_df
        else:
            tmp = tmp.merge(ids_df, on=["folder_number", "subfolder_number"], how="inner")
    if tmp is None:
        return pd.Series([[]] * len(df))
    existing_cols = [col + "_ids" for col in cols if col + "_ids" in tmp.columns]
    fo_list_series = tmp[existing_cols].sum(axis=1)

    return fo_list_series

def clean_repo(auth_token, url, repository_endpoint):

    print("Deleting custom fields records...")
    for field in custom_fields_cols:
        api_endpoint = "/"+pluralize(field)
        resp = requests.get(url + api_endpoint, headers={"X-ArchivesSpace-Session": auth_token}, params={"all_ids": True})
        custom_fields_ids = []
        for obj in json.loads(resp.text):
            custom_fields_ids.append(obj["uri"].split("/")[-1])
        for id in custom_fields_ids:
            resp = requests.delete(url + "/"+field+"/" + str(id), headers={"X-ArchivesSpace-Session": auth_token})

    print("Deleting resources...")
    """Deleting resources"""
    api_endpoint = "/resources"
    resp = requests.get(url + repository_endpoint + api_endpoint, headers={"X-ArchivesSpace-Session": auth_token}, params={"all_ids":True})
    resource_ids = json.loads(resp.text)
    i = 0
    for id in resource_ids:
        if i % 200 == 0:
            print(i)
        resp = requests.delete(url + repository_endpoint + api_endpoint + "/" + str(id), headers={"X-ArchivesSpace-Session": auth_token})
        i += 1

    print("Deleting subjects...")
    """Deleting subjects"""
    api_endpoint = "/subjects"
    resp = requests.get(url + api_endpoint, headers={"X-ArchivesSpace-Session": auth_token}, params={"all_ids": True})
    subject_ids = json.loads(resp.text)
    i = 0
    for id in subject_ids:
        if i % 200 == 0:
            print(i)
        resp = requests.delete(url + api_endpoint + "/" + str(id), headers={"X-ArchivesSpace-Session": auth_token})
        i += 1

    print("Deleting agents...")
    """Deleting person"""
    api_endpoint = "/agents/people"
    resp = requests.get(url + api_endpoint, headers={"X-ArchivesSpace-Session": auth_token}, params={"all_ids":True})
    person_ids = json.loads(resp.text)
    i = 0
    for id in person_ids[1:]:
        if i % 200 == 0:
            print(i)
        resp = requests.delete(url + api_endpoint + "/" + str(id), headers={"X-ArchivesSpace-Session": auth_token})
        i += 1

    """Deleting corporate_entities"""
    api_endpoint = "/agents/corporate_entities"
    resp = requests.get(url + api_endpoint, headers={"X-ArchivesSpace-Session": auth_token}, params={"all_ids":True})
    corporate_ids = json.loads(resp.text)
    i = 0
    for id in corporate_ids[2:]:
        if i % 200 == 0:
            print(i)
        resp = requests.delete(url + api_endpoint + "/" + str(id), headers={"X-ArchivesSpace-Session": auth_token})
        i += 1

def load_template(filename):
    with open(f"{filename}", 'r') as file:
        return json.load(file)

def post_request(url, auth_token, data):
    resp = requests.post(url, headers={"X-ArchivesSpace-Session": auth_token}, json=data)
    return resp

def accept_children(url, auth_token, parent_id, children_uris):
    resp = requests.post(
        f"{url}/archival_objects/{parent_id}/accept_children",
        headers={"X-ArchivesSpace-Session": auth_token},
        params={"children[]": children_uris, "position": 0}
    )
    return resp