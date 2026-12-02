import React from 'react';
import { createRoot } from 'react-dom/client';
import { MotionConfig } from 'motion/react';
import 'lenis/dist/lenis.css';
import './styles.css';
import Dashboard from './Dashboard.jsx';

createRoot(document.getElementById('root')).render(
  <MotionConfig reducedMotion="user" transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}>
    <Dashboard />
  </MotionConfig>,
);
