; ---- 10001CF0 ----
?_0094:
    mov ecx, dword [esp+0CH]
    push ebx
    push ebp
    mov ebp, dword [esp+0CH]
    mov eax, dword [ebp+4H]
    mov ebx, eax
    cmp ebx, ecx
    jbe ?_0095
    mov ebx, ecx
?_0095: test ebx, ebx
    jnz ?_0096
    pop ebp
    xor eax, eax
    pop ebx
    ret
