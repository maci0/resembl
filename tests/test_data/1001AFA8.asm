; ---- 1001AFA8 ----
?_3217:
    mov eax, dword [edx-4H]
    cmp al, bl
    jz ?_3221
    test al, al
    jz ?_3215
    cmp ah, bl
    jz ?_3220
    test ah, ah
    jz ?_3215
    shr eax, 16
    cmp al, bl
    jz ?_3219
    test al, al
    jz ?_3215
    cmp ah, bl
    jz ?_3218
    test ah, ah
    jz ?_3215
    jmp ?_3214
?_3218: pop esi
    pop edi
    lea eax, [edx-1H]
    pop ebx
    ret
?_3219: lea eax, [edx-2H]
    pop esi
    pop edi
    pop ebx
    ret
?_3220: lea eax, [edx-3H]
    pop esi
    pop edi
    pop ebx
    ret
