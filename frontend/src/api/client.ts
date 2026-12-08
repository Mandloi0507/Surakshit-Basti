import axios from 'axios';
import type {
  CellProperties,
  Habitation,
  Site,
  Scenario,
  Assignment,
  GeoJSONFeatureCollection,
  DistrictDetails,
  SystemStatus,
  RoadProperties,
} from '../types';

const API_BASE = import.meta.env.VITE_API_URL || '/api/v1';

export const apiClient = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
});

export const api = {
  // System Status
  getSystemStatus: async (): Promise<SystemStatus> => {
    const res = await apiClient.get<SystemStatus>('/status');
    return res.data;
  },

  // District Details & Boundary
  getDistrictDetails: async (districtId = 'wayanad'): Promise<DistrictDetails> => {
    const res = await apiClient.get<DistrictDetails>(`/districts/${districtId}`);
    return res.data;
  },

  // Cells
  getCells: async (
    districtId = 'wayanad',
    hazardClass?: string,
    limit = 4000,
    rainfallMultiplier?: number
  ): Promise<GeoJSONFeatureCollection<CellProperties>> => {
    const res = await apiClient.get<GeoJSONFeatureCollection<CellProperties>>('/cells', {
      params: {
        district_id: districtId,
        hazard_class: hazardClass,
        limit,
        rainfall_multiplier: rainfallMultiplier,
      },
    });
    return res.data;
  },

  // Roads Infrastructure
  getRoadsGeoJSON: async (districtId = 'wayanad', status?: string): Promise<GeoJSONFeatureCollection<RoadProperties>> => {
    const res = await apiClient.get<GeoJSONFeatureCollection<RoadProperties>>('/roads', {
      params: { district_id: districtId, status },
    });
    return res.data;
  },

  getHealthFacilitiesGeoJSON: async (districtId = 'wayanad'): Promise<GeoJSONFeatureCollection> => {
    const res = await apiClient.get<GeoJSONFeatureCollection>('/roads/health-facilities', {
      params: { district_id: districtId },
    });
    return res.data;
  },

  // Habitations
  getHabitationsGeoJSON: async (districtId = 'wayanad', scenarioId?: string): Promise<GeoJSONFeatureCollection<Habitation>> => {
    const res = await apiClient.get<GeoJSONFeatureCollection<Habitation>>('/habitations', {
      params: { district_id: districtId, scenario_id: scenarioId },
    });
    return res.data;
  },

  getPriorityTable: async (districtId = 'wayanad', scenarioId?: string): Promise<Habitation[]> => {
    const res = await apiClient.get<Habitation[]>('/habitations/priority-table', {
      params: { district_id: districtId, scenario_id: scenarioId },
    });
    return res.data;
  },

  getRealSettlements: async (districtId = 'wayanad'): Promise<GeoJSONFeatureCollection> => {
    const res = await apiClient.get<GeoJSONFeatureCollection>('/habitations/real-settlements', {
      params: { district_id: districtId },
    });
    return res.data;
  },

  getRealAssessment: async (districtId = 'wayanad'): Promise<any> => {
    const res = await apiClient.get('/habitations/real-assessment', {
      params: { district_id: districtId },
    });
    return res.data;
  },

  getHabitationDetail: async (id: string): Promise<Habitation> => {
    const res = await apiClient.get<Habitation>(`/habitations/${id}`);
    return res.data;
  },

  // Sites
  getSitesGeoJSON: async (districtId = 'wayanad', scenarioId?: string): Promise<GeoJSONFeatureCollection<Site>> => {
    const res = await apiClient.get<GeoJSONFeatureCollection<Site>>('/sites', {
      params: { district_id: districtId, scenario_id: scenarioId },
    });
    return res.data;
  },

  getSiteDetail: async (id: string): Promise<Site> => {
    const res = await apiClient.get<Site>(`/sites/${id}`);
    return res.data;
  },

  getGisCandidates: async (districtId = 'wayanad', limit = 10): Promise<GeoJSONFeatureCollection> => {
    const res = await apiClient.get<GeoJSONFeatureCollection>('/sites/gis-candidates', {
      params: { district_id: districtId, limit },
    });
    return res.data;
  },

  // Scenarios
  getScenarios: async (districtId = 'wayanad'): Promise<Scenario[]> => {
    const res = await apiClient.get<Scenario[]>('/scenarios', {
      params: { district_id: districtId },
    });
    return res.data;
  },

  runScenario: async (params: {
    district_id: string;
    name: string;
    rainfall_multiplier: number;
    solver_method: 'greedy' | 'ilp_ortools';
    weight_overrides?: Record<string, number>;
    site_adjustments?: Record<string, number>;
  }): Promise<any> => {
    const res = await apiClient.post('/scenarios/run', params);
    return res.data;
  },

  compareScenarios: async (scen1: string, scen2: string): Promise<any> => {
    const res = await apiClient.get(`/scenarios/${scen1}/compare/${scen2}`);
    return res.data;
  },

  // Assignments
  getAssignments: async (scenarioId: string): Promise<Assignment[]> => {
    const res = await apiClient.get<Assignment[]>('/assignments', {
      params: { scenario_id: scenarioId },
    });
    return res.data;
  },

  getAssignmentFlows: async (scenarioId: string): Promise<GeoJSONFeatureCollection> => {
    const res = await apiClient.get<GeoJSONFeatureCollection>('/assignments/export/geojson', {
      params: { scenario_id: scenarioId },
    });
    return res.data;
  },

  getExportCsvUrl: (scenarioId: string): string => {
    return `${API_BASE}/assignments/export/csv?scenario_id=${scenarioId}`;
  },

  // Seed
  seedDemoData: async (districtId = 'wayanad'): Promise<any> => {
    const res = await apiClient.post('/seed/demo', null, {
      params: { district_id: districtId },
    });
    return res.data;
  },
};

