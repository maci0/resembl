; ---- 1000A9CF ----
?_1111:
    mov eax, dword [ebx+95H]
    push esi
    mov esi, dword [esp+14H]
    push edi
    mov ecx, 38
    mov edi, ebx
    mov dword [ebp+2641FCH], eax
    push ebx
    rep movsd
    movsb
    call ?_1335
    add esp, 4
    mov word [ebx+1H], ax
    mov eax, dword [ebp+2641F4H]
    xor edx, edx
    pop edi
    cmp eax, edx
    pop esi
    jz ?_1114
    mov ecx, dword [eax+95H]
    cmp ecx, edx
    jz ?_1113
?_1112: mov eax, ecx
    mov ecx, dword [eax+95H]
    cmp ecx, edx
    jnz ?_1112
?_1113: mov dword [ebx+91H], eax
    mov dword [ebx+95H], edx
    mov dword [eax+95H], ebx
    pop ebp
    xor eax, eax
    pop ebx
    ret
