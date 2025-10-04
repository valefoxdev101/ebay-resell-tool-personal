"""Vector storage system for market analytics data."""
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from datetime import datetime, timedelta
import json
import gzip
import pickle
from pathlib import Path
import faiss
import pandas as pd
from loguru import logger
from dataclasses import dataclass
import asyncio
import aiofiles


@dataclass
class MarketVector:
    """Vectorized market data point."""
    timestamp: datetime
    vector: np.ndarray
    metadata: Dict[str, Any]
    vector_id: str


class VectorStore:
    """Hybrid vector storage for market analytics."""
    
    def __init__(self, base_path: str = "data/vectors", dim: int = 128):
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)
        self.dimension = dim
        self.index = None
        self.metadata_store = {}
        self.hot_cache = {}  # In-memory cache for recent data
        self.cache_ttl = timedelta(hours=1)
        
        # Initialize FAISS index
        self._init_index()
        
    def _init_index(self):
        """Initialize FAISS index for similarity search."""
        # Using IVF index for scalability
        nlist = 100  # Number of clusters
        quantizer = faiss.IndexFlatL2(self.dimension)
        self.index = faiss.IndexIVFFlat(quantizer, self.dimension, nlist)
        
        # Train if we have existing data
        existing_file = self.base_path / "faiss.index"
        if existing_file.exists():
            self.index = faiss.read_index(str(existing_file))
            self._load_metadata()
            
    def vectorize_market_data(self, data: Dict[str, Any]) -> np.ndarray:
        """Convert market data to vector representation."""
        # Extract key features
        features = []
        
        # Price features (normalized)
        if 'price' in data:
            price = float(data['price'])
            features.extend([
                price / 1000,  # Normalized price
                np.log1p(price),  # Log scale
            ])
            
        # Volume/demand features
        if 'monthly_sales' in data:
            sales = float(data['monthly_sales'])
            features.extend([
                sales / 10000,  # Normalized sales
                np.log1p(sales),
            ])
            
        # Competition features
        if 'competition_level' in data:
            comp_map = {'low': 0.2, 'medium': 0.5, 'high': 0.8}
            features.append(comp_map.get(data['competition_level'], 0.5))
            
        # Profit features
        if 'profit_margin' in data:
            features.append(data['profit_margin'] / 100)
            
        # ROI features
        if 'roi' in data:
            features.append(data['roi'] / 100)
            
        # Category encoding (simplified)
        if 'category' in data:
            cat_map = {'electronics': 0, 'fashion': 0.33, 'home': 0.66, 'toys': 1}
            features.append(cat_map.get(data['category'], 0.5))
            
        # Time features
        if 'timestamp' in data:
            ts = data['timestamp']
            if isinstance(ts, str):
                ts = datetime.fromisoformat(ts)
            features.extend([
                ts.hour / 24,  # Hour of day
                ts.weekday() / 7,  # Day of week
                ts.day / 31,  # Day of month
            ])
            
        # Pad or truncate to target dimension
        feature_vector = np.array(features, dtype=np.float32)
        
        if len(feature_vector) < self.dimension:
            # Pad with zeros
            feature_vector = np.pad(feature_vector, (0, self.dimension - len(feature_vector)))
        else:
            # Truncate
            feature_vector = feature_vector[:self.dimension]
            
        return feature_vector
        
    async def add_market_data(self, data: Dict[str, Any], data_id: Optional[str] = None) -> str:
        """Add market data to vector store."""
        # Generate ID if not provided
        if not data_id:
            data_id = f"{data.get('aliexpress_id', 'unknown')}_{datetime.utcnow().timestamp()}"
            
        # Vectorize data
        vector = self.vectorize_market_data(data)
        
        # Add to FAISS index
        self.index.add(np.array([vector]))
        
        # Store metadata
        self.metadata_store[data_id] = {
            'data': data,
            'timestamp': datetime.utcnow().isoformat(),
            'vector_idx': len(self.metadata_store)
        }
        
        # Add to hot cache
        self.hot_cache[data_id] = MarketVector(
            timestamp=datetime.utcnow(),
            vector=vector,
            metadata=data,
            vector_id=data_id
        )
        
        # Persist periodically
        if len(self.metadata_store) % 100 == 0:
            await self._persist_to_disk()
            
        return data_id
        
    async def search_similar(self, query_data: Dict[str, Any], k: int = 10) -> List[Tuple[str, float, Dict[str, Any]]]:
        """Find similar market conditions."""
        # Vectorize query
        query_vector = self.vectorize_market_data(query_data)
        
        # Search in FAISS
        distances, indices = self.index.search(np.array([query_vector]), k)
        
        results = []
        for i, (dist, idx) in enumerate(zip(distances[0], indices[0])):
            if idx >= 0:  # Valid index
                # Find metadata by index
                for data_id, meta in self.metadata_store.items():
                    if meta['vector_idx'] == idx:
                        results.append((data_id, float(dist), meta['data']))
                        break
                        
        return results
        
    async def get_time_range_vectors(self, start_time: datetime, end_time: datetime) -> List[MarketVector]:
        """Get vectors within time range."""
        vectors = []
        
        for data_id, meta in self.metadata_store.items():
            timestamp = datetime.fromisoformat(meta['timestamp'])
            if start_time <= timestamp <= end_time:
                # Reconstruct vector
                idx = meta['vector_idx']
                vector = self.index.reconstruct(idx)
                
                vectors.append(MarketVector(
                    timestamp=timestamp,
                    vector=vector,
                    metadata=meta['data'],
                    vector_id=data_id
                ))
                
        return sorted(vectors, key=lambda x: x.timestamp)
        
    async def compress_and_archive(self, older_than_days: int = 7) -> Dict[str, Any]:
        """Compress and archive old data."""
        cutoff_date = datetime.utcnow() - timedelta(days=older_than_days)
        
        # Separate hot and cold data
        hot_data = {}
        cold_data = {}
        
        for data_id, meta in self.metadata_store.items():
            timestamp = datetime.fromisoformat(meta['timestamp'])
            if timestamp > cutoff_date:
                hot_data[data_id] = meta
            else:
                cold_data[data_id] = meta
                
        # Compress cold data
        if cold_data:
            archive_path = self.base_path / f"archive_{cutoff_date.strftime('%Y%m%d')}.gz"
            
            async with aiofiles.open(archive_path, 'wb') as f:
                compressed = gzip.compress(pickle.dumps(cold_data))
                await f.write(compressed)
                
            # Remove from active index
            for data_id in cold_data:
                del self.metadata_store[data_id]
                
        return {
            'archived_count': len(cold_data),
            'archive_size_bytes': archive_path.stat().st_size if cold_data else 0,
            'remaining_active': len(hot_data)
        }
        
    async def _persist_to_disk(self):
        """Persist index and metadata to disk."""
        try:
            # Save FAISS index
            faiss.write_index(self.index, str(self.base_path / "faiss.index"))
            
            # Save metadata
            meta_path = self.base_path / "metadata.json"
            async with aiofiles.open(meta_path, 'w') as f:
                await f.write(json.dumps(self.metadata_store, indent=2))
                
            logger.info(f"Persisted {len(self.metadata_store)} vectors to disk")
            
        except Exception as e:
            logger.error(f"Error persisting to disk: {e}")
            
    def _load_metadata(self):
        """Load metadata from disk."""
        meta_path = self.base_path / "metadata.json"
        if meta_path.exists():
            with open(meta_path, 'r') as f:
                self.metadata_store = json.load(f)
                
    def get_memory_usage(self) -> Dict[str, Any]:
        """Get current memory usage statistics."""
        index_size = self.index.ntotal * self.dimension * 4  # float32
        metadata_size = len(json.dumps(self.metadata_store).encode())
        cache_size = len(self.hot_cache) * self.dimension * 4
        
        return {
            'index_vectors': self.index.ntotal,
            'index_size_mb': index_size / (1024 * 1024),
            'metadata_size_mb': metadata_size / (1024 * 1024),
            'cache_size_mb': cache_size / (1024 * 1024),
            'total_size_mb': (index_size + metadata_size + cache_size) / (1024 * 1024)
        }
        
    async def cleanup_cache(self):
        """Remove expired items from hot cache."""
        current_time = datetime.utcnow()
        expired_keys = []
        
        for key, vector in self.hot_cache.items():
            if current_time - vector.timestamp > self.cache_ttl:
                expired_keys.append(key)
                
        for key in expired_keys:
            del self.hot_cache[key]
            
        return len(expired_keys)