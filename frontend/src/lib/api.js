import axios from "axios";

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
export const API = `${BACKEND_URL}/api`;

export const fetchDashboard = async () => (await axios.get(`${API}/dashboard`)).data;
