export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[]

export type Database = {
  // Allows to automatically instantiate createClient with right options
  // instead of createClient<Database, { PostgrestVersion: 'XX' }>(URL, KEY)
  __InternalSupabase: {
    PostgrestVersion: "14.18"
  }
  public: {
    Tables: {
      distribution_compatibility_declarations: {
        Row: {
          created_at: string
          declaration: Json
          package_id: string
          package_version: string
          sha256: string
        }
        Insert: {
          created_at?: string
          declaration: Json
          package_id: string
          package_version: string
          sha256: string
        }
        Update: {
          created_at?: string
          declaration?: Json
          package_id?: string
          package_version?: string
          sha256?: string
        }
        Relationships: []
      }
      distribution_publishers: {
        Row: {
          active: boolean
          created_at: string
          email: string | null
          id: string
          user_id: string | null
        }
        Insert: {
          active?: boolean
          created_at?: string
          email?: string | null
          id?: string
          user_id?: string | null
        }
        Update: {
          active?: boolean
          created_at?: string
          email?: string | null
          id?: string
          user_id?: string | null
        }
        Relationships: []
      }
      distribution_release_history: {
        Row: {
          bytes: number
          created_at: string
          description: string
          distribution_manifest: Json | null
          index_bytes: number | null
          index_sha256: string | null
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence: number
          sha256: string
          transport: string
        }
        Insert: {
          bytes: number
          created_at?: string
          description?: string
          distribution_manifest?: Json | null
          index_bytes?: number | null
          index_sha256?: string | null
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence: number
          sha256: string
          transport: string
        }
        Update: {
          bytes?: number
          created_at?: string
          description?: string
          distribution_manifest?: Json | null
          index_bytes?: number | null
          index_sha256?: string | null
          map_name?: string
          object_path?: string
          package_id?: string
          package_version?: string
          publication_status?: string
          release_sequence?: number
          sha256?: string
          transport?: string
        }
        Relationships: []
      }
      distribution_releases: {
        Row: {
          bytes: number
          created_at: string
          description: string
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence: number
          sha256: string
        }
        Insert: {
          bytes: number
          created_at?: string
          description?: string
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence: number
          sha256: string
        }
        Update: {
          bytes?: number
          created_at?: string
          description?: string
          map_name?: string
          object_path?: string
          package_id?: string
          package_version?: string
          publication_status?: string
          release_sequence?: number
          sha256?: string
        }
        Relationships: []
      }
      distribution_uploads: {
        Row: {
          bytes: number
          created_at: string
          description: string
          expires_at: string
          finalized_at: string | null
          id: string
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence: number | null
          sha256: string
          status: string
          user_id: string
        }
        Insert: {
          bytes: number
          created_at?: string
          description?: string
          expires_at: string
          finalized_at?: string | null
          id?: string
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence?: number | null
          sha256: string
          status?: string
          user_id: string
        }
        Update: {
          bytes?: number
          created_at?: string
          description?: string
          expires_at?: string
          finalized_at?: string | null
          id?: string
          map_name?: string
          object_path?: string
          package_id?: string
          package_version?: string
          publication_status?: string
          release_sequence?: number | null
          sha256?: string
          status?: string
          user_id?: string
        }
        Relationships: []
      }
      distribution_uploads_v2: {
        Row: {
          bytes: number
          created_at: string
          description: string
          distribution_manifest: Json
          expires_at: string
          finalized_at: string | null
          id: string
          index_bytes: number
          index_sha256: string
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence: number | null
          sha256: string
          status: string
          user_id: string
        }
        Insert: {
          bytes: number
          created_at?: string
          description?: string
          distribution_manifest: Json
          expires_at: string
          finalized_at?: string | null
          id?: string
          index_bytes: number
          index_sha256: string
          map_name: string
          object_path: string
          package_id: string
          package_version: string
          publication_status: string
          release_sequence?: number | null
          sha256: string
          status?: string
          user_id: string
        }
        Update: {
          bytes?: number
          created_at?: string
          description?: string
          distribution_manifest?: Json
          expires_at?: string
          finalized_at?: string | null
          id?: string
          index_bytes?: number
          index_sha256?: string
          map_name?: string
          object_path?: string
          package_id?: string
          package_version?: string
          publication_status?: string
          release_sequence?: number | null
          sha256?: string
          status?: string
          user_id?: string
        }
        Relationships: []
      }
      distribution_validators: {
        Row: {
          active: boolean
          created_at: string
          email: string | null
          id: string
          user_id: string | null
        }
        Insert: {
          active?: boolean
          created_at?: string
          email?: string | null
          id?: string
          user_id?: string | null
        }
        Update: {
          active?: boolean
          created_at?: string
          email?: string | null
          id?: string
          user_id?: string | null
        }
        Relationships: []
      }
    }
    Views: {
      [_ in never]: never
    }
    Functions: {
      abandon_distribution_upload: {
        Args: { p_upload_id: string }
        Returns: Json
      }
      abandon_distribution_upload_v2: {
        Args: { p_upload_id: string }
        Returns: Json
      }
      can_publish_distribution: { Args: never; Returns: boolean }
      can_read_distribution: { Args: never; Returns: boolean }
      can_upload_distribution_object: {
        Args: { p_name: string }
        Returns: boolean
      }
      distribution_catalog_v2: { Args: never; Returns: Json }
      distribution_catalog_v3: { Args: never; Returns: Json }
      distribution_global_reservation_check: {
        Args: {
          p_hash: string
          p_id: string
          p_transport: string
          p_version: string
        }
        Returns: undefined
      }
      distribution_published_path: {
        Args: { p_name: string }
        Returns: boolean
      }
      distribution_publisher_matches: {
        Args: { p_user_id: string }
        Returns: boolean
      }
      distribution_upload_status_v2: {
        Args: { p_upload_id: string }
        Returns: Json
      }
      distribution_upload_view: {
        Args: { u: Database["public"]["Tables"]["distribution_uploads"]["Row"] }
        Returns: Json
      }
      distribution_upload_view_v2: {
        Args: {
          u: Database["public"]["Tables"]["distribution_uploads_v2"]["Row"]
        }
        Returns: Json
      }
      distribution_validate_v2: {
        Args: {
          p_index_bytes: number
          p_index_sha256: string
          p_manifest: Json
          p_release: Json
        }
        Returns: undefined
      }
      distribution_validator_matches: {
        Args: { p_confirmed: boolean; p_email: string; p_user_id: string }
        Returns: boolean
      }
      finalize_distribution_upload: {
        Args: { p_upload_id: string }
        Returns: Json
      }
      finalize_distribution_upload_v2: {
        Args: { p_upload_id: string }
        Returns: Json
      }
      register_distribution_release: {
        Args: { p_release: Json }
        Returns: undefined
      }
      reserve_distribution_upload: { Args: { p_release: Json }; Returns: Json }
      reserve_distribution_upload_v2: {
        Args: {
          p_distribution: Json
          p_index_bytes: number
          p_index_sha256: string
          p_release: Json
        }
        Returns: Json
      }
      reserve_distribution_upload_v2_with_compatibility: {
        Args: {
          p_declaration: Json
          p_distribution: Json
          p_index_bytes: number
          p_index_sha256: string
          p_release: Json
        }
        Returns: Json
      }
      reserve_distribution_upload_with_compatibility: {
        Args: { p_declaration: Json; p_release: Json }
        Returns: Json
      }
      validate_distribution_compatibility: {
        Args: { p_declaration: Json }
        Returns: undefined
      }
    }
    Enums: {
      [_ in never]: never
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
}

type DatabaseWithoutInternals = Omit<Database, "__InternalSupabase">

type DefaultSchema = DatabaseWithoutInternals[Extract<keyof Database, "public">]

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] &
        DefaultSchema["Views"])
    ? (DefaultSchema["Tables"] &
        DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
        Row: infer R
      }
      ? R
      : never
    : never

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Insert: infer I
      }
      ? I
      : never
    : never

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Update: infer U
      }
      ? U
      : never
    : never

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends (DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never) = never,
> = DefaultSchemaEnumNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
    ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
    : never

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends (PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never) = never,
> = PublicCompositeTypeNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
    ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
    : never

export const Constants = {
  public: {
    Enums: {},
  },
} as const

