import React, { useCallback, useEffect, useState } from 'react';
import { apiClient } from './api/client';
import { Sidebar } from './components/Sidebar';
import { BatchProcessingPage } from './pages/BatchProcessingPage';
import { DashboardPage } from './pages/DashboardPage';
import { HdrDolbyVisionPage } from './pages/HdrDolbyVisionPage';
import { HistoryPage } from './pages/HistoryPage';
import { Mp4PatcherPage } from './pages/Mp4PatcherPage';
import { SettingsPage } from './pages/SettingsPage';
import { TestLabPage } from './pages/TestLabPage';
import { VideoAnalyzerPage } from './pages/VideoAnalyzerPage';
import { VideoOptimizerPage } from './pages/VideoOptimizerPage';
import { QuickConvertPage } from './pages/QuickConvertPage';
import type { DashboardResponse, NavSection, VideoAnalysisReport } from './types/api';

export const Root: React.FC = () => {
  return <QuickConvertPage />;
};

export const App: React.FC = () => {
  const [section, setSection] = useState<NavSection>('dashboard');
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [loadingDash, setLoadingDash] = useState(false);
  const [activeReport, setActiveReport] = useState<VideoAnalysisReport | null>(null);

  const loadDashboard = useCallback(async () => {
    setLoadingDash(true);
    try {
      const data = await apiClient.getDashboard();
      setDashboard(data);
    } catch {
      // Handled gracefully in UI
    } finally {
      setLoadingDash(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleReportReady = (report: VideoAnalysisReport, target?: NavSection) => {
    setActiveReport(report);
    loadDashboard();
    if (target) setSection(target);
  };

  return (
    <div className="min-h-screen flex text-black">
      <Sidebar
        active={section}
        onSelect={setSection}
        engineStatus={dashboard?.engine.status || 'checking'}
      />

      <main className="flex-1 w-full p-6 lg:p-10 overflow-y-auto">
        {section === 'dashboard' && (
          <DashboardPage
            data={dashboard}
            loading={loadingDash}
            onRefresh={loadDashboard}
            onNavigate={setSection}
          />
        )}

        {section === 'analyzer' && (
          <VideoAnalyzerPage
            activeReport={activeReport}
            onReportReady={(r) => handleReportReady(r)}
          />
        )}

        {section === 'hdr' && (
          <HdrDolbyVisionPage activeReport={activeReport} onNavigate={setSection} />
        )}

        {section === 'optimizer' && (
          <VideoOptimizerPage activeReport={activeReport} onJobDone={loadDashboard} />
        )}

        {section === 'patcher' && (
          <Mp4PatcherPage activeReport={activeReport} onPatchDone={loadDashboard} />
        )}

        {section === 'testlab' && (
          <TestLabPage activeReport={activeReport} onExperimentRecorded={loadDashboard} />
        )}

        {section === 'batch' && <BatchProcessingPage onBatchDone={loadDashboard} />}

        {section === 'history' && (
          <HistoryPage onOpenReport={(r, target) => handleReportReady(r, target)} />
        )}

        {section === 'settings' && <SettingsPage onSaved={loadDashboard} />}
      </main>
    </div>
  );
};

export default App;
