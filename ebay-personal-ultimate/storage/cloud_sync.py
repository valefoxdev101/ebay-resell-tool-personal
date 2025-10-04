"""Cloud synchronization for analytics data."""
import os
import json
import gzip
import asyncio
import aiohttp
import aiofiles
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta
from pathlib import Path
import hashlib
from loguru import logger
from dataclasses import dataclass
import base64


@dataclass
class CloudConfig:
    """Cloud storage configuration."""
    provider: str  # 'github', 's3', 'gcs'
    bucket_name: Optional[str] = None
    repo_name: Optional[str] = None
    branch: str = "data"
    max_file_size_mb: int = 95  # GitHub limit is 100MB
    

class CloudSync:
    """Handles cloud synchronization of analytics data."""
    
    def __init__(self, config: CloudConfig):
        self.config = config
        self.local_cache = Path("data/cloud_cache")
        self.local_cache.mkdir(parents=True, exist_ok=True)
        self.sync_manifest = self.local_cache / "sync_manifest.json"
        self._load_manifest()
        
    def _load_manifest(self):
        """Load sync manifest."""
        if self.sync_manifest.exists():
            with open(self.sync_manifest, 'r') as f:
                self.manifest = json.load(f)
        else:
            self.manifest = {
                'last_sync': None,
                'files': {},
                'total_size_mb': 0
            }
            
    async def sync_to_github(self, data: Dict[str, Any], filename: str) -> bool:
        """Sync data to GitHub (for small datasets only)."""
        try:
            # Compress data
            compressed = gzip.compress(json.dumps(data).encode())
            size_mb = len(compressed) / (1024 * 1024)
            
            if size_mb > self.config.max_file_size_mb:
                logger.warning(f"File too large for GitHub: {size_mb:.2f}MB")
                return False
                
            # Prepare for GitHub API
            token = os.getenv('GITHUB_TOKEN')
            if not token:
                logger.error("No GitHub token found")
                return False
                
            headers = {
                'Authorization': f'token {token}',
                'Accept': 'application/vnd.github.v3+json'
            }
            
            # Get current file SHA (if exists)
            async with aiohttp.ClientSession() as session:
                # Check if file exists
                url = f"https://api.github.com/repos/{self.config.repo_name}/contents/analytics/{filename}"
                async with session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        existing = await resp.json()
                        sha = existing.get('sha')
                    else:
                        sha = None
                        
                # Create/update file
                content_b64 = base64.b64encode(compressed).decode()
                
                payload = {
                    'message': f'Update analytics data: {filename}',
                    'content': content_b64,
                    'branch': self.config.branch
                }
                
                if sha:
                    payload['sha'] = sha
                    
                async with session.put(url, headers=headers, json=payload) as resp:
                    if resp.status in [200, 201]:
                        logger.info(f"Successfully synced {filename} to GitHub")
                        
                        # Update manifest
                        self.manifest['files'][filename] = {
                            'size_mb': size_mb,
                            'last_sync': datetime.utcnow().isoformat(),
                            'sha': hashlib.sha256(compressed).hexdigest()
                        }
                        self.manifest['last_sync'] = datetime.utcnow().isoformat()
                        await self._save_manifest()
                        
                        return True
                    else:
                        error = await resp.text()
                        logger.error(f"GitHub sync failed: {error}")
                        return False
                        
        except Exception as e:
            logger.error(f"Error syncing to GitHub: {e}")
            return False
            
    async def archive_to_cloud(self, local_path: Path, archive_name: str) -> bool:
        """Archive large datasets to cloud storage."""
        if self.config.provider == 'github':
            # For GitHub, we need to split large files
            return await self._archive_to_github_chunks(local_path, archive_name)
        elif self.config.provider == 's3':
            return await self._archive_to_s3(local_path, archive_name)
        else:
            logger.error(f"Unsupported provider: {self.config.provider}")
            return False
            
    async def _archive_to_github_chunks(self, local_path: Path, archive_name: str) -> bool:
        """Archive to GitHub in chunks."""
        chunk_size = self.config.max_file_size_mb * 1024 * 1024  # Convert to bytes
        chunks = []
        
        # Read and chunk file
        async with aiofiles.open(local_path, 'rb') as f:
            chunk_num = 0
            while True:
                chunk = await f.read(chunk_size)
                if not chunk:
                    break
                    
                chunk_filename = f"{archive_name}.part{chunk_num:03d}"
                success = await self.sync_to_github(
                    {'data': base64.b64encode(chunk).decode()},
                    chunk_filename
                )
                
                if not success:
                    return False
                    
                chunks.append(chunk_filename)
                chunk_num += 1
                
        # Create manifest for chunks
        manifest = {
            'original_file': archive_name,
            'chunks': chunks,
            'total_size': local_path.stat().st_size,
            'created_at': datetime.utcnow().isoformat()
        }
        
        return await self.sync_to_github(manifest, f"{archive_name}.manifest.json")
        
    async def _archive_to_s3(self, local_path: Path, archive_name: str) -> bool:
        """Archive to S3 (requires boto3)."""
        try:
            import boto3
            from botocore.exceptions import ClientError
            
            s3_client = boto3.client('s3')
            
            # Upload file
            s3_client.upload_file(
                str(local_path),
                self.config.bucket_name,
                f"analytics/{archive_name}"
            )
            
            logger.info(f"Successfully archived {archive_name} to S3")
            return True
            
        except ImportError:
            logger.error("boto3 not installed. Run: pip install boto3")
            return False
        except ClientError as e:
            logger.error(f"S3 upload failed: {e}")
            return False
            
    async def get_cloud_usage(self) -> Dict[str, Any]:
        """Get cloud storage usage statistics."""
        total_size = sum(f['size_mb'] for f in self.manifest['files'].values())
        
        return {
            'provider': self.config.provider,
            'total_files': len(self.manifest['files']),
            'total_size_mb': total_size,
            'last_sync': self.manifest.get('last_sync'),
            'files': list(self.manifest['files'].keys())
        }
        
    async def cleanup_old_files(self, days: int = 30) -> int:
        """Remove old files from cloud."""
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        removed = 0
        
        for filename, info in list(self.manifest['files'].items()):
            file_date = datetime.fromisoformat(info['last_sync'])
            if file_date < cutoff_date:
                # Remove from cloud (implementation depends on provider)
                if await self._delete_cloud_file(filename):
                    del self.manifest['files'][filename]
                    removed += 1
                    
        await self._save_manifest()
        return removed
        
    async def _delete_cloud_file(self, filename: str) -> bool:
        """Delete file from cloud storage."""
        if self.config.provider == 'github':
            # GitHub deletion requires SHA
            logger.warning(f"GitHub deletion not implemented for {filename}")
            return False
        return False
        
    async def _save_manifest(self):
        """Save sync manifest."""
        async with aiofiles.open(self.sync_manifest, 'w') as f:
            await f.write(json.dumps(self.manifest, indent=2))