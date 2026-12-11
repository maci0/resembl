; ---- 1000B8A0 ----
?_1227:
    mov ecx, dword [eax+194H]
    mov eax, dword [ebx+6H]
    cmp ecx, eax
    jge ?_1228
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
