; ---- 10014B31 ----
?_2276:
    mov ebx, dword [esp+14H]
    mov eax, dword [edi+4H]
    mov ecx, dword [ebx+14H]
    lea esi, [ebx+14H]
    cmp eax, ecx
    jz ?_2277
    push ebx
    push edi
    mov byte [ebx], 2
    call ?_1110
    add esp, 8
    inc eax
    neg eax
    sbb eax, eax
    pop edi
    neg eax
    pop esi
    dec eax
    pop ebx
    ret
