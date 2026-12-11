; ---- 10022F29 ----
?_4772:
    push ebx
    mul ecx
    mov ebx, eax
    mov eax, dword [esp+8H]
    mul dword [esp+14H]
    add ebx, eax
    mov eax, dword [esp+8H]
    mul ecx
    add edx, ebx
    pop ebx
    ret 16
