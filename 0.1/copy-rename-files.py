import os
import shutil

# 📁 Set your folders here
source_folder = r"Z:\Data Warehouse\Sravanthi\MPD_UAT_2025"
destination_folder = r"C:\Users\kg988dl\PycharmProjects\practice"

dates = [
    20250529,
    20250530,
    20250603,
    20250604,
    20250605,
    20250609,
    20250610,
    20250611,
    20250613,
    20250616,
    20250617,
    20250618,
    20250619,
    20250623,
    20250625,
    20250626,
    20250627,
    20250630,
    20250701,
    20250702,
    20250703,
    20250707,
    20250708,
    20250709,
    20250710,
    20250711,
    20250612,
]


# 🪄 Optional: Set a renaming rule
def rename_file(original_name, index):
    name, ext = os.path.splitext(original_name)
    return f"{index}_{name}{ext}"


# 🚚 Copy and rename
def copy_and_rename_files():
    file_folder = ""
    for j in dates:
        file_folder = f"{source_folder}\\{j}\\Sailpoint"

        # if not os.path.exists(destination_folder):
        #     os.makedirs(destination_folder)

        for i, filename in enumerate(os.listdir(file_folder)):
            src_path = os.path.join(file_folder, filename)
            print(src_path)
            if os.path.isfile(src_path):
                new_name = rename_file(filename, j)
                dest_path = os.path.join(destination_folder, new_name)
                shutil.copy2(src_path, dest_path)
                print(f"Copied: {src_path} ➡️ {dest_path}\n")


copy_and_rename_files()
