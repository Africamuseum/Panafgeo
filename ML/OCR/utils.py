import base64
import cv2
import json
import numpy as np

def load_ops(ops_path):
    with open(ops_path, "r") as f:
        return json.load(f)

def display_image(img, title):
    """
    Displays an image using OpenCV.

    Args:
        img (numpy.ndarray): The image to display.
    """
    resized_img = cv2.resize(img, (0, 0), fx=0.25, fy=0.25)
    cv2.imshow(title, resized_img)
    cv2.waitKey(0)
    cv2.destroyAllWindows()

def read_image(pool, img_path):
    data = pool.read_file(img_path)
    return load_image(data, img_path)

def load_image(data, img_path):
    if not data:
        raise ValueError(f"Empty file (0 bytes): {img_path}")
    
    try:
        img = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    except cv2.error as e:
        raise ValueError(f"Could not decode image: {img_path}") from e
    if img is None:
        raise ValueError(f"Could not decode image: {img_path}")
    height, width = img.shape[:2]
    # If file is too heavy, Tesseract will get stuck
    if width > 8000 or height > 8000:
        img = downsample_for_ocr(img)
    return img

def display_segments(segments, title):
    """
    Displays a list of image segments using OpenCV.

    Args:
        segments (list): A list of image segments to display.
        title (str): The title for the display window.
    """
    for i, segment in enumerate(segments):
        resized_segment = cv2.resize(segment, (0, 0), fx=0.25, fy=0.25)
        cv2.imshow(f"{title} - Segment {i+1}", resized_segment)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

def setup_response(img_path, model, params):
    extracted_data = {}
    extracted_data["img_name"] = img_path.split("/")[-1].split(".")[0]
    extracted_data["extension"] = img_path.split("/")[-1].split(".")[1]
    extracted_data["img_path"] = img_path
    extracted_data["engine"] = model
    extracted_data["params"] = params
    return extracted_data

def get_file_b64(img):
    resized_img = cv2.resize(img, (0, 0), fx=0.2, fy=0.2)
    success, buffer = cv2.imencode('.png', resized_img)
    url64=img_to_base64(buffer)
    return url64

def img_to_base64(img):
    encoded_string=None
    encoded_string = base64.b64encode(img).decode("utf-8")
    encoded_string = "data:image/png;base64,"+encoded_string
    return encoded_string

def downsample_for_ocr(img, max_dimension=4000):
    """Resize an oversized scan down to a reasonable size for Tesseract OCR."""
    height, width = img.shape[:2]

    if max(width, height) > max_dimension:
        scale = max_dimension / max(width, height)
        new_width = int(width * scale)
        new_height = int(height * scale)

        img = cv2.resize(img, (new_width, new_height), interpolation=cv2.INTER_AREA)

    return img

def decompose_folder_structure(df):
    """
    Split the image name of each row into its folder structure components.

    The image name encodes the folders the image comes from. Each component is
    extracted into its own column.

    Args:
        df (pandas.DataFrame): Rows with image name to process.

    Returns:
        pandas.DataFrame: The dataframe with the folder structure columns added.
    """

    df["depth_level"] = df["img_name"].str.count("_")

    df["folder_id"] = df["img_name"].str.split("_").str[0]
    df["file_id"] = df["img_name"].str.split("_").str[-1]

    df["subfolder_id"] = np.where(df["depth_level"].isin([2, 3]), df["img_name"].str.split("_").str[1], None)
    df["subsubfolder_id"] = np.where(df["depth_level"] == 3, df["img_name"].str.split("_").str[2], None)
    return df

def relative_folder(df):
    folder_ids_series = df["folder_id"].astype(str).str.zfill(5)
    subfolder_ids_series = df["subfolder_id"].astype(str).str.zfill(2)
    subsubfolder_ids_series = df["subsubfolder_id"].astype(str).str.zfill(2)

    two_level_depth_mask = df["subfolder_id"].notna()
    third_level_depth_mask = df["subsubfolder_id"].notna()

    conditions = [
        two_level_depth_mask & third_level_depth_mask,
        two_level_depth_mask & ~third_level_depth_mask,
    ]
    choices = [
        folder_ids_series + "/" + folder_ids_series + "_" + subfolder_ids_series + "/" + folder_ids_series + "_" + subfolder_ids_series + "_" + subsubfolder_ids_series,
        folder_ids_series + "/" + folder_ids_series + "_" + subfolder_ids_series,
    ]
    return np.select(conditions, choices, default=folder_ids_series)