import os
import urllib.request
import zipfile
import shutil

def download_and_extract_ffmpeg():
    project_dir = os.path.dirname(os.path.abspath(__file__))
    ffmpeg_dir = os.path.join(project_dir, "ffmpeg")
    bin_dir = os.path.join(ffmpeg_dir, "bin")
    
    # If already installed, skip
    if os.path.exists(os.path.join(bin_dir, "ffmpeg.exe")) and os.path.exists(os.path.join(bin_dir, "ffprobe.exe")):
        print("[INFO] FFmpeg is already installed locally.")
        return True

    os.makedirs(bin_dir, exist_ok=True)
    
    # Check if winget package exists to avoid downloading from internet
    winget_packages_root = r"C:\Users\Santosh\AppData\Local\Microsoft\WinGet\Packages"
    copied_from_winget = False
    if os.path.exists(winget_packages_root):
        print("[INFO] Checking winget packages directory for FFmpeg...")
        try:
            for entry in os.listdir(winget_packages_root):
                if "Gyan.FFmpeg" in entry:
                    package_dir = os.path.join(winget_packages_root, entry)
                    if os.path.isdir(package_dir):
                        for sub_entry in os.listdir(package_dir):
                            if "ffmpeg" in sub_entry.lower():
                                winget_bin_dir = os.path.join(package_dir, sub_entry, "bin")
                                winget_ffmpeg = os.path.join(winget_bin_dir, "ffmpeg.exe")
                                winget_ffprobe = os.path.join(winget_bin_dir, "ffprobe.exe")
                                if os.path.exists(winget_ffmpeg) and os.path.exists(winget_ffprobe):
                                    print(f"[INFO] Found FFmpeg in winget path: {winget_bin_dir}")
                                    print("[INFO] Copying local binaries to project folder...")
                                    shutil.copy2(winget_ffmpeg, os.path.join(bin_dir, "ffmpeg.exe"))
                                    shutil.copy2(winget_ffprobe, os.path.join(bin_dir, "ffprobe.exe"))
                                    print("[SUCCESS] Successfully copied FFmpeg from winget directory!")
                                    copied_from_winget = True
                                    break
                        if copied_from_winget:
                            break
        except Exception as e:
            print(f"[WARNING] Failed to copy from winget: {e}. Will fall back to downloading.")

    if copied_from_winget:
        return True
        
    url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
    zip_path = os.path.join(project_dir, "ffmpeg.zip")
    
    print(f"[INFO] Downloading portable FFmpeg from: {url}")
    print("This might take a minute...")
    try:
        # Download the file
        req = urllib.request.Request(
            url, 
            headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'}
        )
        with urllib.request.urlopen(req) as response, open(zip_path, 'wb') as out_file:
            shutil.copyfileobj(response, out_file)
            
        print("[INFO] Download complete. Extracting binaries...")
        
        # Extract only ffmpeg.exe and ffprobe.exe
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for member in zip_ref.namelist():
                filename = os.path.basename(member)
                if filename in ["ffmpeg.exe", "ffprobe.exe"]:
                    # Get target path
                    target_path = os.path.join(bin_dir, filename)
                    # Extract it
                    with zip_ref.open(member) as source, open(target_path, 'wb') as target:
                        shutil.copyfileobj(source, target)
                    print(f"  Extracted: {filename}")
                    
        print("[SUCCESS] Portable FFmpeg binaries set up successfully in project folder!")
        return True
        
    except Exception as e:
        print(f"[ERROR] Failed to download/extract FFmpeg: {e}")
        return False
        
    finally:
        # Clean up zip file
        if os.path.exists(zip_path):
            try:
                os.remove(zip_path)
                print("[INFO] Cleaned up temporary ZIP archive.")
            except:
                pass

if __name__ == "__main__":
    download_and_extract_ffmpeg()
