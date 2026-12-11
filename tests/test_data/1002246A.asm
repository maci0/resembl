; ---- 1002246A ----
?_4619:
    mov eax, dword [esp+4H]
    push esi
    push edi
    mov edx, dword [eax+8H]
    mov ecx, dword [eax+4H]
    mov esi, edx
    mov edi, ecx
    shl esi, 31
    shr ecx, 1
    or ecx, esi
    mov dword [eax+4H], ecx
    mov ecx, dword [eax]
    shl edi, 31
    shr ecx, 1
    shr edx, 1
    or ecx, edi
    pop edi
    mov dword [eax+8H], edx
    mov dword [eax], ecx
    pop esi
    ret
