; ---- 1000AA50 ----
?_1115:
    mov eax, dword [esp+8H]
    mov edx, dword [esp+4H]
    push esi
    mov ecx, dword [eax+91H]
    test ecx, ecx
    jz ?_1116
    mov esi, dword [eax+95H]
    mov dword [ecx+95H], esi
    jmp ?_1117
?_1116: mov ecx, dword [eax+95H]
    mov dword [edx+2641F4H], ecx
?_1117: mov ecx, dword [eax+95H]
    test ecx, ecx
    jz ?_1118
    mov esi, dword [eax+91H]
    mov dword [ecx+91H], esi
?_1118: mov dword [eax+91H], 0
    mov ecx, dword [edx+2641FCH]
    mov dword [eax+95H], ecx
    mov dword [edx+2641FCH], eax
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
