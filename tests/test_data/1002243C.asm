; ---- 1002243C ----
?_4618:
    mov eax, dword [esp+4H]
    push esi
    push edi
    mov esi, dword [eax]
    mov edi, dword [eax+4H]
    mov ecx, esi
    add esi, esi
    mov dword [eax], esi
    lea esi, [edi+edi]
    shr ecx, 31
    or esi, ecx
    mov ecx, dword [eax+8H]
    mov edx, edi
    mov dword [eax+4H], esi
    shr edx, 31
    shl ecx, 1
    or ecx, edx
    pop edi
    mov dword [eax+8H], ecx
    pop esi
    ret
