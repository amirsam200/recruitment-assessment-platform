export type OperationsAdmin = {
  id: string;
  username: string;
  name: string;
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
};

export type OperationsHRUser = {
  id: string;
  username: string;
  name: string;
  is_active: boolean;
  organization_id: string;
};

export type OrganizationCreate = {
  name: string;
  slug: string;
};

export type OperationsHRUserCreate = {
  username: string;
  password: string;
  name: string;
};
