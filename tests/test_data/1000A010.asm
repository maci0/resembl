; ---- 1000A010 ----
?_1047:
    push ebx
    mov ebx, dword [imp_WS2_32_Ordinal_3]
    push esi
    push edi
    mov edi, dword [imp_WS2_32_Ordinal_22]
    mov esi, ?_5763
?_1048: mov eax, dword [esi-14H]
    test eax, eax
    jz ?_1049
    mov eax, dword [esi]
    push 2
    push eax
    call edi
    mov ecx, dword [esi]
    push ecx
    call ebx
?_1049: add esi, 2507364
    cmp esi, ?_5772
    jl ?_1048
    mov edx, dword [?_5759]
    push 2
    push edx
    call edi
    mov eax, dword [?_5759]
    push eax
    call ebx
    call near [imp_WS2_32_Ordinal_116]
    call ?_2765
    call ?_2404
    call ?_2407
    call ?_2418
    call ?_0686
    call ?_0255
    pop edi
    pop esi
    pop ebx
    ret
