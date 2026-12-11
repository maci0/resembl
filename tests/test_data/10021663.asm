; ---- 10021663 ----
?_4453:
    mov eax, dword [esp+8H]
    mov ecx, dword [esp+4H]
    push esi
    push 3
    sub ecx, eax
    pop edx
?_4454: mov esi, dword [eax]
    mov dword [ecx+eax], esi
    add eax, 4
    dec edx
    jnz ?_4454
    pop esi
    ret
