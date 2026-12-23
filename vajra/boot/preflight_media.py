from dataclasses import dataclass
from vajra.boot.backend import check_backend_available
from vajra.boot.iso_inspector import IsoInspectionError, inspect_iso
import shutil
from vajra.boot.large_file_policy import choose_strategy, LargeFilePolicyError

class MediaPreflightError(RuntimeError): pass

@dataclass(frozen=True)
class MediaPreflightResult:
    extracted_bytes:int
    required_bytes:int
    strategy:str
    windows_install_media:bool
    large_file_count:int
    summary:str

def estimate_required_bytes(files,overhead_ratio=0.08,reserve_bytes=256*1024**2):
    total=sum(max(0,int(size)) for _,size in files)
    return int(total*(1.0+overhead_ratio))+reserve_bytes

def run_media_preflight(image,target_size_bytes,plan):
    check_backend_available(plan)
    try:
        info = inspect_iso(image)
    except (IsoInspectionError, OSError, UnicodeError) as exc:
        raise MediaPreflightError(f"Could not inspect the ISO. {exc}") from exc
    files=info.get("files",[])
    if not any(size > 0 for _, size in files):
        raise MediaPreflightError("The ISO contains no readable file data.")
    extracted=sum(max(0,int(size)) for _,size in files)
    required=estimate_required_bytes(files)
    try: strategy=choose_strategy(info,plan.file_system)
    except LargeFilePolicyError as e: raise MediaPreflightError(str(e)) from e
    if strategy == "split_windows_wim":
        if any(path.replace(chr(92), "/") != "sources/install.wim" for path, _ in info["large_files"]):
            raise MediaPreflightError("Only sources/install.wim can be split for FAT32. Use raw mode.")
        for tool in ("wimlib-imagex", "cp"):
            if not shutil.which(tool):
                raise MediaPreflightError(f"{tool} is required to prepare this Windows image.")
    if required>int(target_size_bytes):
        raise MediaPreflightError(f"Estimated requirement is {required} bytes but selected USB reports {target_size_bytes} bytes.")
    summary=(f"Estimated extracted data: {extracted} bytes\n"
             f"Estimated required capacity: {required} bytes\n"
             f"Large files: {len(info['large_files'])}\n"
             f"Strategy: {strategy}")
    return MediaPreflightResult(extracted,required,strategy,info["windows_install_media"],len(info["large_files"]),summary)
