; ---- 1001A6A1 ----
?_3088:
    push edi
    call ?_3096
    push 1
    pop edi
    cmp dword [?_5571], edi
    jnz ?_3089
    push dword [esp+8H]
    call near [imp_GetCurrentProcess]
    push eax
    call near [imp_TerminateProcess]
?_3089: cmp dword [esp+0CH], 0
    push ebx
    mov ebx, dword [esp+14H]
    mov dword [?_5570], edi
    mov byte [?_5569], bl
    jnz ?_3094
    mov eax, dword [?_5820]
    test eax, eax
    jz ?_3093
    mov ecx, dword [?_5819]
    push esi
    lea esi, [ecx-4H]
    cmp esi, eax
    jc ?_3092
?_3090: mov eax, dword [esi]
    test eax, eax
    jz ?_3091
    call eax
?_3091: sub esi, 4
    cmp esi, dword [?_5820]
    jnc ?_3090
?_3092: pop esi
?_3093: push ?_5052
    push ?_5051
    call ?_3098
    pop ecx
    pop ecx
?_3094: push ?_5054
    push ?_5053
    call ?_3098
    pop ecx
    pop ecx
    test ebx, ebx
    pop ebx
    jz ?_3095
    call ?_3097
    pop edi
    ret
