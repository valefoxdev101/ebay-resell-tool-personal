import { useEffect, useRef } from 'react';
import { io, Socket } from 'socket.io-client';
import { enqueueSnackbar } from 'notistack';
import { useAuth } from './useAuth';

const WS_URL = import.meta.env.VITE_WS_URL || 'ws://localhost:5000';

export const useWebSocket = () => {
  const socketRef = useRef<Socket | null>(null);
  const { isAuthenticated } = useAuth();

  useEffect(() => {
    if (isAuthenticated && !socketRef.current) {
      socketRef.current = io(WS_URL, {
        withCredentials: true,
        transports: ['websocket', 'polling'],
      });

      socketRef.current.on('connect', () => {
        console.log('WebSocket connected');
      });

      socketRef.current.on('activity', (data) => {
        enqueueSnackbar(data.description, { 
          variant: data.type.includes('error') ? 'error' : 'info',
          autoHideDuration: 4000,
        });
      });

      socketRef.current.on('disconnect', () => {
        console.log('WebSocket disconnected');
      });

      socketRef.current.on('error', (error) => {
        console.error('WebSocket error:', error);
      });
    }

    return () => {
      if (socketRef.current && !isAuthenticated) {
        socketRef.current.disconnect();
        socketRef.current = null;
      }
    };
  }, [isAuthenticated]);

  return socketRef.current;
};