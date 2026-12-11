; ---- 1000A91F ----
?_1106:
    mov eax, dword [ebx+95H]
    push esi
    mov esi, dword [esp+14H]
    push edi
    mov ecx, 38
    mov edi, ebx
    mov dword [ebp+2641F8H], eax
    push ebx
    rep movsd
    movsb
    call ?_1335
    add esp, 4
    mov word [ebx+1H], ax
    mov eax, dword [ebp+2641F0H]
    xor edx, edx
    pop edi
    cmp eax, edx
    pop esi
    jz ?_1109
    mov ecx, dword [eax+95H]
    cmp ecx, edx
    jz ?_1108
?_1107: mov eax, ecx
    mov ecx, dword [eax+95H]
    cmp ecx, edx
    jnz ?_1107
?_1108: mov dword [ebx+91H], eax
    mov dword [ebx+95H], edx
    mov dword [eax+95H], ebx
    pop ebp
    xor eax, eax
    pop ebx
    ret
